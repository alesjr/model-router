"""Bounded, read-only snapshots from the existing local Codex control socket.

No process, database, log collector or configuration is created by this module.
Runtime model metadata is reported, not independent verification of a backend.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import struct
import time
from uuid import UUID


ROOT_SOURCES = ["cli", "vscode", "exec", "appServer"]
CHILD_SOURCES = ["subAgent", "subAgentReview", "subAgentCompact",
                 "subAgentThreadSpawn", "subAgentOther"]
WAITING_FLAGS = frozenset({"waitingOnApproval", "waitingOnUserInput"})
_VALUE_OPTIONS = {"-C", "--cd", "-c", "--config", "-m", "--model", "-p", "--profile",
                  "-s", "--sandbox", "-a", "--ask-for-approval", "--enable", "--disable",
                  "-i", "--image", "--add-dir", "--local-provider"}


class _Unavailable(Exception):
    """Only fixed, non-sensitive reason codes leave the client."""


def _uuid(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = UUID(value)
    except ValueError:
        return None
    return str(parsed) if str(parsed) == value.lower() else None


def resolve_status_scope(argv, env):
    """Never infer a current session from recency, a picker or prompt text."""
    if env.get("CODEX_SESSION_ID"):
        return _uuid(env["CODEX_SESSION_ID"])
    positionals = []
    index = 0
    arguments = list(argv)
    while index < len(arguments):
        arg = arguments[index]
        if arg == "--":
            break
        if arg in _VALUE_OPTIONS:
            index += 2
            continue
        if arg in {"--last", "--all"}:
            return None
        if not arg.startswith("-"):
            positionals.append(arg)
        index += 1
    if len(positionals) == 2 and positionals[0] == "resume":
        return _uuid(positionals[1])
    return None


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise _Unavailable("timeout")
    return remaining


class _WebSocketRPC:
    """Minimal RFC 6455 client over AF_UNIX; JSON-RPC responses only."""

    MAX_MESSAGE = 2 * 1024 * 1024
    MAX_TOTAL = 16 * 1024 * 1024
    ALLOWED = frozenset({"initialize", "initialized", "thread/list", "thread/read"})

    def __init__(self, path, deadline):
        self.deadline = deadline
        self.sock = None
        self.buffer = bytearray()
        self.received = 0
        self.frames = 0
        self.request_id = 0
        try:
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.settimeout(_remaining(deadline))
            self.sock.connect(str(path))
            self._handshake()
            self("initialize", {"clientInfo": {"name": "model_router_status", "version": "1"},
                                "capabilities": {"experimentalApi": True}})
            self("initialized", {})
        except Exception:
            self.close()
            raise

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            finally:
                self.sock = None

    def _send(self, data):
        self.sock.settimeout(_remaining(self.deadline))
        self.sock.sendall(data)

    def _receive(self, size):
        self.sock.settimeout(_remaining(self.deadline))
        data = self.sock.recv(size)
        if not data:
            raise _Unavailable("disconnected")
        self.received += len(data)
        if self.received > self.MAX_TOTAL:
            raise _Unavailable("response_limit")
        return data

    def _exact(self, size):
        while len(self.buffer) < size:
            self.buffer.extend(self._receive(min(65536, size - len(self.buffer))))
        result = bytes(self.buffer[:size])
        del self.buffer[:size]
        return result

    def _handshake(self):
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        self._send(("GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\n"
                    "Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                    f"Sec-WebSocket-Key: {key}\r\n\r\n").encode("ascii"))
        while b"\r\n\r\n" not in self.buffer:
            if len(self.buffer) >= 8192:
                raise _Unavailable("handshake_failed")
            self.buffer.extend(self._receive(min(1024, 8192 - len(self.buffer))))
        header, tail = bytes(self.buffer).split(b"\r\n\r\n", 1)
        self.buffer = bytearray(tail)
        lines = header.decode("ascii").split("\r\n")
        if lines[0].split(" ", 2)[:2] != ["HTTP/1.1", "101"]:
            raise _Unavailable("handshake_failed")
        fields = {}
        for line in lines[1:]:
            name, value = line.split(":", 1)
            name = name.strip().lower()
            if name in fields:
                raise _Unavailable("handshake_failed")
            fields[name] = value.strip()
        expected = base64.b64encode(hashlib.sha1(
            (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
        ).digest()).decode("ascii")
        if (fields.get("sec-websocket-accept") != expected
                or fields.get("upgrade", "").lower() != "websocket"
                or "upgrade" not in {part.strip() for part in fields.get("connection", "").lower().split(",")}
                or "sec-websocket-extensions" in fields):
            raise _Unavailable("handshake_failed")

    def _frame(self, opcode, body):
        size = len(body)
        if size > self.MAX_MESSAGE:
            raise _Unavailable("response_limit")
        header = bytes((0x80 | opcode, 0x80 | size)) if size < 126 else (
            bytes((0x80 | opcode, 0x80 | 126)) + struct.pack("!H", size) if size < 65536 else
            bytes((0x80 | opcode, 0x80 | 127)) + struct.pack("!Q", size))
        mask = os.urandom(4)
        self._send(header + mask + bytes(value ^ mask[index % 4] for index, value in enumerate(body)))

    def _message(self):
        body = bytearray()
        fragmented = False
        while True:
            self.frames += 1
            if self.frames > 4096:
                raise _Unavailable("response_limit")
            first, second = self._exact(2)
            final, opcode = bool(first & 0x80), first & 0x0f
            if first & 0x70 or second & 0x80:
                raise _Unavailable("invalid_frame")
            size = second & 0x7f
            if opcode >= 8 and (not final or size > 125):
                raise _Unavailable("invalid_frame")
            if size == 126:
                size = struct.unpack("!H", self._exact(2))[0]
            elif size == 127:
                size = struct.unpack("!Q", self._exact(8))[0]
            if size > self.MAX_MESSAGE or len(body) + size > self.MAX_MESSAGE:
                raise _Unavailable("response_limit")
            payload = self._exact(size)
            if opcode == 8:
                raise _Unavailable("disconnected")
            if opcode == 9:
                self._frame(10, payload)
                continue
            if opcode == 10:
                continue
            if opcode not in {0, 1} or (opcode == 0) != fragmented:
                raise _Unavailable("invalid_frame")
            body.extend(payload)
            if final:
                return json.loads(body.decode("utf-8"))
            fragmented = True

    def __call__(self, method, params):
        if method not in self.ALLOWED or (method == "thread/read" and params.get("includeTurns") is not False):
            raise _Unavailable("method_not_allowed")
        request = {"jsonrpc": "2.0", "method": method, "params": params}
        if method != "initialized":
            self.request_id += 1
            request["id"] = self.request_id
        self._frame(1, json.dumps(request, separators=(",", ":")).encode("utf-8"))
        if method == "initialized":
            return {}
        for _ in range(256):
            reply = self._message()
            if not isinstance(reply, dict):
                raise _Unavailable("invalid_response")
            # Ignore notifications without retaining their contents. Never
            # answer server requests or subscribe to a thread's event stream.
            if "id" not in reply:
                continue
            if reply.get("id") != self.request_id:
                raise _Unavailable("invalid_response")
            if "error" in reply:
                raise _Unavailable("query_failed")
            result = reply.get("result")
            if not isinstance(result, dict):
                raise _Unavailable("invalid_response")
            return result
        raise _Unavailable("response_limit")


def _identifier(value):
    if not isinstance(value, str) or not value or len(value) > 256 or not value.isprintable():
        raise _Unavailable("invalid_metadata")
    return value


def _metadata(thread):
    """Discard previews, titles, messages and every other unneeded field."""
    if not isinstance(thread, dict):
        raise _Unavailable("invalid_metadata")
    source = thread.get("source")
    source_parent = None
    if isinstance(source, dict):
        subagent = source.get("subAgent")
        if isinstance(subagent, dict):
            spawn = subagent.get("thread_spawn", subagent.get("spawn"))
            if isinstance(spawn, dict):
                source_parent = spawn.get("parent_thread_id")
        source = source.get("kind") or ("subAgent" if "subAgent" in source else None)
    if source is not None and (not isinstance(source, str) or len(source) > 256):
        raise _Unavailable("invalid_metadata")
    parent = thread.get("parentThreadId")
    if parent is not None and source_parent is not None and parent != source_parent:
        raise _Unavailable("conflicting_ancestry")
    parent = parent if parent is not None else source_parent
    if parent is not None:
        parent = _identifier(parent)
    state = thread.get("status")
    flags = []
    kind = None
    if isinstance(state, dict):
        kind = state.get("type")
        flags = state.get("activeFlags", [])
        if not isinstance(flags, list) or any(not isinstance(flag, str) or flag not in WAITING_FLAGS for flag in flags):
            raise _Unavailable("unknown_status")
    model = thread.get("model")
    if model is not None and (not isinstance(model, str) or len(model) > 512):
        raise _Unavailable("invalid_metadata")
    cwd = thread.get("cwd")
    if cwd is not None and (not isinstance(cwd, str) or not cwd or len(cwd) > 4096):
        raise _Unavailable("invalid_metadata")
    return {"id": _identifier(thread.get("id")), "parent": parent,
            "source": source if isinstance(source, str) else None,
            "cwd": cwd, "status": kind, "flags": list(dict.fromkeys(flags)),
            "model": model or None}


class RuntimeStatusClient:
    """One fresh connection and one total deadline per snapshot; no caching."""

    def __init__(self, socket_path=None, timeout=2.0, *, rpc=None):
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
        self.socket_path = Path(socket_path) if socket_path is not None else home / "app-server-control" / "app-server-control.sock"
        if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive")
        self.timeout = timeout
        self.rpc = rpc

    def snapshot(self, project, session_id=None):
        project = str(Path(project).expanduser().resolve())
        scope = {"kind": "session" if session_id is not None else "project",
                 "id": session_id, "project": project}
        payload = {"available": False, "source": "codex_runtime", "scope": scope, "agents": []}
        transport = None
        deadline = time.monotonic() + self.timeout
        try:
            if session_id is not None and _uuid(session_id) is None:
                raise _Unavailable("invalid_session")
            if self.rpc is None:
                transport = _WebSocketRPC(self.socket_path, deadline)
            rpc = self.rpc if self.rpc is not None else transport
            pages = 0
            records = 0

            def call(method, params):
                _remaining(deadline)
                result = rpc(method, params)
                _remaining(deadline)
                if not isinstance(result, dict):
                    raise _Unavailable("invalid_response")
                return result

            def listed(**selection):
                nonlocal pages, records
                cursor = None
                seen = set()
                values = {}
                while True:
                    pages += 1
                    if pages > 100:
                        raise _Unavailable("pagination_limit")
                    params = {"limit": 100, "useStateDbOnly": True, "modelProviders": [], **selection}
                    if cursor is not None:
                        params["cursor"] = cursor
                    result = call("thread/list", params)
                    data = result.get("data")
                    if not isinstance(data, list) or "nextCursor" not in result:
                        raise _Unavailable("invalid_response")
                    records += len(data)
                    if records > 10000:
                        raise _Unavailable("response_limit")
                    for item in data:
                        metadata = _metadata(item)
                        prior = values.get(metadata["id"])
                        if prior is not None and prior != metadata:
                            raise _Unavailable("conflicting_metadata")
                        values[metadata["id"]] = metadata
                    cursor = result.get("nextCursor")
                    if cursor is None:
                        return values
                    if not isinstance(cursor, str) or not cursor or len(cursor) > 4096 or cursor in seen:
                        raise _Unavailable("invalid_cursor")
                    seen.add(cursor)

            def read(thread_id):
                metadata = _metadata(call("thread/read", {"threadId": thread_id, "includeTurns": False}).get("thread"))
                if metadata["id"] != thread_id:
                    raise _Unavailable("conflicting_metadata")
                return metadata

            if session_id is not None:
                roots = {session_id: read(session_id)}
                already_read = {session_id}
            else:
                roots = listed(cwd=project, sourceKinds=ROOT_SOURCES)
                already_read = set()
                selected = {}
                for tid, root in roots.items():
                    if root["cwd"] is None:
                        raise _Unavailable("invalid_scope")
                    if str(Path(root["cwd"]).expanduser().resolve()) != project:
                        continue
                    if root["parent"] is not None or root["source"] not in ROOT_SOURCES:
                        raise _Unavailable("invalid_scope")
                    selected[tid] = root
                roots = selected
            metadata = dict(roots)
            membership = {}
            for root_id in roots:
                descendants = listed(ancestorThreadId=root_id, sourceKinds=CHILD_SOURCES)
                for tid, child in descendants.items():
                    if tid in roots or (tid in membership and membership[tid] != root_id):
                        raise _Unavailable("conflicting_ancestry")
                    membership[tid] = root_id
                    metadata[tid] = child
            for tid, summary in list(metadata.items()):
                # Unloaded summaries are definitive inactive runtime metadata.
                # Loaded/unknown summaries need a read for current status/model.
                if tid not in already_read and (summary["status"] != "notLoaded"
                                                or (tid in membership and summary["parent"] is None)):
                    metadata[tid] = read(tid)
                current = metadata[tid]
                if current["status"] not in {"active", "idle", "notLoaded", "systemError"}:
                    raise _Unavailable("unknown_status")
                if tid in roots and tid != session_id and (current["parent"] is not None or current["cwd"] is None
                        or str(Path(current["cwd"]).expanduser().resolve()) != project):
                    raise _Unavailable("invalid_scope")
            for tid, root_id in membership.items():
                cursor = tid
                seen = set()
                while cursor != root_id:
                    if cursor in seen or cursor not in metadata or len(seen) >= 128:
                        raise _Unavailable("invalid_ancestry")
                    seen.add(cursor)
                    cursor = metadata[cursor]["parent"]
            _remaining(deadline)
            agents = [{"thread_id": tid, "parent_thread_id": item["parent"],
                       "role": "coordinator" if tid in roots else "worker",
                       "status": item["status"], "active_flags": item["flags"],
                       "model_reported": item["model"], "model_verified": False}
                      for tid, item in sorted(metadata.items())]
            active = [a for a in agents if a["status"] == "active"]
            waiting = [a for a in active if WAITING_FLAGS.intersection(a["active_flags"])]
            payload.update(available=True, agents=agents, counts={
                "running": len(active) - len(waiting), "waiting": len(waiting),
                "active": len(active),
                "system_errors": sum(a["status"] == "systemError" for a in agents),
                "active_by_role": {role: sum(a["role"] == role for a in active)
                                   for role in ("coordinator", "worker")}})
        except _Unavailable as exc:
            payload["reason"] = str(exc)
        except (TimeoutError, socket.timeout):
            payload["reason"] = "timeout"
        except Exception:
            # The API can contain sensitive error messages: never echo them.
            payload["reason"] = "runtime_unavailable"
        finally:
            if transport is not None:
                transport.close()
        return payload
