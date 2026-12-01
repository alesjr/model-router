"""Read-only contracts for live Codex runtime status, using injected RPCs only."""

import os
import base64
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

SCRIPTS = Path(__file__).resolve().parents[1] / "model-router" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from runtime_status import RuntimeStatusClient, resolve_status_scope  # noqa: E402
from codex_status import format_status  # noqa: E402


PROJECT = "/work/project"
OTHER = "/work/other"
SESSION_A = "11111111-1111-4111-8111-111111111111"
SESSION_B = "22222222-2222-4222-8222-222222222222"


def summary(thread_id, cwd=PROJECT, source="cli", parent=None):
    return {"id": thread_id, "cwd": cwd, "source": source,
            **({"parentThreadId": parent} if parent else {})}


def detail(thread_id, *, status="active", model="gpt-6-luna", parent=None,
           cwd=PROJECT, source="cli", flags=None):
    return {"id": thread_id, "cwd": cwd, "source": source, "model": model,
            "status": {"type": status, **({"activeFlags": flags} if flags is not None else {})},
            **({"parentThreadId": parent} if parent else {})}


class FakeRPC:
    """Small protocol fixture: result dictionaries, matching the injected RPC contract."""

    def __init__(self, roots=(), descendants=None, threads=None, *, errors=None):
        self.roots = list(roots)
        self.descendants = {key: list(value) for key, value in (descendants or {}).items()}
        self.threads = dict(threads or {})
        self.errors = dict(errors or {})
        self.calls = []

    def __call__(self, method, params):
        params = dict(params)
        self.calls.append((method, params))
        if method in self.errors:
            raise self.errors[method]
        if method == "thread/list":
            if params.get("ancestorThreadId"):
                records = self.descendants.get(params["ancestorThreadId"], [])
            else:
                records = self.roots
            cursor = params.get("cursor")
            if cursor == "page-2":
                page = params.get("page_two", records)
                return {"data": page, "nextCursor": None}
            return {"data": records, "nextCursor": None}
        if method == "thread/read":
            thread_id = params.get("threadId", params.get("thread_id", params.get("id")))
            return {"thread": self.threads[thread_id]}
        raise AssertionError(f"unexpected RPC method {method}")


class FakeWebSocket:
    """Socket-level fixture for the public client transport, with no real server."""

    GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    def __init__(self, *, invalid_accept=False, closed=False, oversized=False):
        self.invalid_accept = invalid_accept
        self.closed = closed
        self.oversized = oversized
        self.buffer = bytearray()
        self.handshake_done = False
        self.masked_client_frames = 0
        self.methods = []
        self.connected_path = None
        self.closed_socket = False

    def settimeout(self, _timeout):
        pass

    def connect(self, path):
        self.connected_path = path

    def sendall(self, data):
        if not self.handshake_done:
            request = data.decode("ascii")
            key = next(line.split(":", 1)[1].strip() for line in request.split("\r\n")
                       if line.lower().startswith("sec-websocket-key:"))
            accept = base64.b64encode(hashlib.sha1((key + self.GUID).encode("ascii")).digest()).decode("ascii")
            if self.invalid_accept:
                accept = "invalid"
            self.buffer.extend(("HTTP/1.1 101 Switching Protocols\r\n"
                                "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                                f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode("ascii"))
            self.handshake_done = True
            return

        if self.closed:
            return
        if self.oversized:
            self.buffer.extend(bytes((0x81, 127)) + struct.pack("!Q", 2**24))
            self.oversized = False
            return

        if len(data) < 6:
            return
        first, second = data[0], data[1]
        self.assert_client_mask = bool(second & 0x80)
        if not self.assert_client_mask:
            raise AssertionError("client WebSocket frame was not masked")
        self.masked_client_frames += 1
        length = second & 0x7f
        offset = 2
        if length == 126:
            length = struct.unpack("!H", data[offset:offset + 2])[0]
            offset += 2
        elif length == 127:
            length = struct.unpack("!Q", data[offset:offset + 8])[0]
            offset += 8
        mask = data[offset:offset + 4]
        offset += 4
        body = bytes(value ^ mask[index % 4] for index, value in enumerate(data[offset:offset + length]))
        request = json.loads(body.decode("utf-8"))
        method = request["method"]
        params = request.get("params", {})
        self.methods.append(method)
        if method == "initialized":
            return
        result = self._result(method, params)
        if "id" in request:
            self.buffer.extend(self._server_frame(json.dumps({
                "jsonrpc": "2.0", "id": request["id"], "result": result,
            }).encode("utf-8")))

    def _result(self, method, params):
        if method == "initialize":
            return {"protocolVersion": "1", "serverInfo": {"name": "fake", "version": "1"},
                    "capabilities": {}}
        if method == "thread/list":
            if params.get("ancestorThreadId"):
                return {"data": [], "nextCursor": None}
            return {"data": [summary("root")], "nextCursor": None}
        if method == "thread/read":
            return {"thread": detail("root")}
        raise AssertionError(f"unexpected RPC method {method}")

    @staticmethod
    def _server_frame(body):
        size = len(body)
        if size < 126:
            header = bytes((0x81, size))
        elif size < 65536:
            header = bytes((0x81, 126)) + struct.pack("!H", size)
        else:
            header = bytes((0x81, 127)) + struct.pack("!Q", size)
        return header + body

    def recv(self, size):
        if self.closed and not self.buffer:
            return b""
        if not self.buffer:
            return b""
        chunk = bytes(self.buffer[:size])
        del self.buffer[:size]
        return chunk

    def close(self):
        self.closed_socket = True


class RuntimeSnapshotTests(unittest.TestCase):
    def client(self, rpc):
        return RuntimeStatusClient(rpc=rpc)

    def test_old_112_completed_workers_do_not_appear_but_current_root_and_worker_do(self):
        old_threads = [f"old-{index:03d}" for index in range(112)]
        old_summaries = [summary(thread_id, parent="root") for thread_id in old_threads]
        old_details = {thread_id: detail(
            thread_id, status="notLoaded" if index % 2 == 0 else "idle",
            model="gpt-historical-112", parent="root",
        ) for index, thread_id in enumerate(old_threads)}
        old_details.update({
            "root": detail("root", model="gpt-6.2"),
            "worker": detail("worker", model="gpt-6-luna", parent="root"),
        })
        rpc = FakeRPC(
            roots=[summary("root")],
            descendants={"root": [summary("worker", parent="root"), *old_summaries]},
            threads=old_details,
        )
        payload = self.client(rpc).snapshot(PROJECT)
        self.assertTrue(payload["available"])
        active = {a["thread_id"] for a in payload["agents"] if a["status"] == "active"}
        self.assertEqual(active, {"root", "worker"})
        self.assertEqual(len(active), 2)
        self.assertEqual({a["model_reported"] for a in payload["agents"] if a["status"] == "active"},
                         {"gpt-6.2", "gpt-6-luna"})
        self.assertTrue(all(a["model_verified"] is False for a in payload["agents"]))
        rendered = format_status(payload, width=239)
        self.assertIn("gpt-6.2", rendered)
        self.assertIn("gpt-6-luna", rendered)
        self.assertNotIn("gpt-historical-112", rendered)
        self.assertNotIn("stale", str(payload).lower())

    def test_project_scope_includes_all_matching_roots_nested_workers_and_outside_cwd_children(self):
        roots = [summary("r1", source="cli"), summary("r2", source={"kind": "vscode"}),
                 summary("other-root", OTHER)]
        descendants = {
            "r1": [summary("w1", OTHER, "subAgent", "r1"), summary("nested", PROJECT, "subAgent", "w1")],
            "r2": [summary("w2", parent="r2")],
            "other-root": [summary("other-child", parent="other-root")],
        }
        threads = {item["id"]: detail(item["id"], parent=item.get("parentThreadId"), cwd=item["cwd"])
                   for item in roots + sum(descendants.values(), [])}
        payload = self.client(FakeRPC(roots, descendants, threads)).snapshot(PROJECT)
        self.assertEqual({a["thread_id"] for a in payload["agents"]}, {"r1", "r2", "w1", "nested", "w2"})
        self.assertNotIn("other-root", {a["thread_id"] for a in payload["agents"]})
        self.assertEqual(payload["scope"]["kind"], "project")

    def test_project_default_is_not_guessed_from_a_root_or_current_history(self):
        rpc = FakeRPC()
        payload = self.client(rpc).snapshot(PROJECT)
        self.assertTrue(payload["available"])
        self.assertEqual(payload["agents"], [])
        self.assertEqual(payload["scope"], {"kind": "project", "id": None, "project": PROJECT})
        self.assertTrue(all(method == "thread/list" for method, _ in rpc.calls))

    def test_session_scope_reads_only_the_requested_tree(self):
        rpc = FakeRPC(descendants={SESSION_A: [summary("a-worker", parent=SESSION_A)]},
                      threads={SESSION_A: detail(SESSION_A), "a-worker": detail("a-worker", parent=SESSION_A)})
        payload = self.client(rpc).snapshot(PROJECT, session_id=SESSION_A)
        self.assertEqual(payload["scope"]["kind"], "session")
        self.assertEqual(payload["scope"]["id"], SESSION_A)
        self.assertEqual({a["thread_id"] for a in payload["agents"]}, {SESSION_A, "a-worker"})
        self.assertFalse(any(params.get("ancestorThreadId") == SESSION_B
                             for _, params in rpc.calls))

    def test_idle_root_with_active_child_counts_only_child_as_running(self):
        rpc = FakeRPC([summary("root")], {"root": [summary("child", parent="root")]},
                      {"root": detail("root", status="idle"),
                       "child": detail("child", parent="root", status="active")})
        agents = self.client(rpc).snapshot(PROJECT)["agents"]
        self.assertEqual({a["thread_id"] for a in agents if a["status"] == "active"}, {"child"})
        self.assertEqual(next(a for a in agents if a["thread_id"] == "root")["role"], "coordinator")

    def test_system_error_root_does_not_hide_an_active_root_or_invalidate_snapshot(self):
        rpc = FakeRPC([summary("broken"), summary("active")], threads={
            "broken": detail("broken", status="systemError"),
            "active": detail("active", status="active"),
        })
        payload = self.client(rpc).snapshot(PROJECT)
        self.assertTrue(payload["available"])
        self.assertEqual(payload["counts"]["active"], 1)
        self.assertEqual(payload["counts"]["running"], 1)
        self.assertEqual(payload["counts"]["system_errors"], 1)
        self.assertEqual({agent["thread_id"] for agent in payload["agents"]
                          if agent["status"] == "active"}, {"active"})

    def test_successful_two_page_root_and_descendant_queries_count_deduplicated_candidates(self):
        class TwoPageRPC(FakeRPC):
            def __call__(self, method, params):
                params = dict(params)
                self.calls.append((method, params))
                if method == "thread/list":
                    key = params.get("ancestorThreadId", "roots")
                    cursor = params.get("cursor")
                    if key == "roots":
                        if cursor is None:
                            return {"data": [summary("r1")], "nextCursor": "roots-page-2"}
                        if cursor == "roots-page-2":
                            return {"data": [summary("r1"), summary("r2")], "nextCursor": None}
                    elif key == "r1":
                        if cursor is None:
                            return {"data": [summary("w1", parent="r1")],
                                    "nextCursor": "r1-page-2"}
                        if cursor == "r1-page-2":
                            return {"data": [summary("w1", parent="r1"),
                                             summary("w2", parent="r1")], "nextCursor": None}
                    elif key == "r2":
                        return {"data": [], "nextCursor": None}
                    raise AssertionError(f"unexpected pagination cursor: {params}")
                return super().__call__(method, params)

        threads = {thread_id: detail(thread_id, parent="r1" if thread_id.startswith("w") else None)
                   for thread_id in ("r1", "r2", "w1", "w2")}
        rpc = TwoPageRPC(threads=threads)
        payload = self.client(rpc).snapshot(PROJECT)
        self.assertTrue(payload["available"])
        self.assertEqual({agent["thread_id"] for agent in payload["agents"]},
                         {"r1", "r2", "w1", "w2"})
        self.assertEqual(payload["counts"]["active"], 4)
        list_calls = [(method, params) for method, params in rpc.calls if method == "thread/list"]
        self.assertEqual(len(list_calls), 5)
        self.assertTrue(all(params.get("useStateDbOnly") is True for _, params in list_calls))
        self.assertTrue(all(method in {"thread/list", "thread/read"} for method, _ in rpc.calls))

    def test_current_reused_worker_status_and_model_come_from_runtime_metadata(self):
        rpc = FakeRPC([summary("root")], {"root": [summary("worker", parent="root")]}, {
            "root": detail("root"), "worker": detail("worker", parent="root", model="gpt-6.1", status="idle"),
        })
        client = self.client(rpc)
        first = next(a for a in client.snapshot(PROJECT)["agents"] if a["thread_id"] == "worker")
        self.assertEqual(first["status"], "idle")
        self.assertEqual(first["model_reported"], "gpt-6.1")

        rpc.threads["worker"] = detail("worker", parent="root", model="gpt-6.2", status="active")
        second = next(a for a in client.snapshot(PROJECT)["agents"] if a["thread_id"] == "worker")
        self.assertEqual(second["status"], "active")
        self.assertEqual(second["model_reported"], "gpt-6.2")

    def test_waiting_flags_are_preserved_for_separate_waiting_count(self):
        rpc = FakeRPC([summary("root")], threads={
            "root": detail("root", flags=["waitingOnApproval", "waitingOnUserInput"]),
        })
        agent = self.client(rpc).snapshot(PROJECT)["agents"][0]
        self.assertEqual(agent["active_flags"], ["waitingOnApproval", "waitingOnUserInput"])

    def test_unavailable_socket_and_unsupported_required_query_never_report_zero(self):
        missing = self.client(FakeRPC(errors={"thread/list": RuntimeError("private server detail")})).snapshot(PROJECT)
        self.assertFalse(missing["available"])
        self.assertEqual(missing["agents"], [])
        self.assertNotIn("private server detail", str(missing))
        self.assertTrue(missing.get("reason"))

    def test_partial_pagination_is_unavailable_instead_of_a_complete_empty_snapshot(self):
        class FailsAfterFirstPage(FakeRPC):
            def __call__(self, method, params):
                if method == "thread/list":
                    self.calls.append((method, dict(params)))
                    if len([call for call in self.calls if call[0] == method]) == 1:
                        return {"data": [summary("root")], "nextCursor": "continue"}
                    raise TimeoutError("pagination timeout")
                return super().__call__(method, params)
        rpc = FailsAfterFirstPage()
        payload = self.client(rpc).snapshot(PROJECT)
        self.assertFalse(payload["available"])
        self.assertEqual(len([call for call in rpc.calls if call[0] == "thread/list"]), 2)

    def test_page_cursor_loop_is_bounded_and_does_not_claim_complete_zero(self):
        class LoopRPC(FakeRPC):
            def __call__(self, method, params):
                self.calls.append((method, dict(params)))
                if method == "thread/list":
                    return {"data": [], "nextCursor": "same"}
                return super().__call__(method, params)
        rpc = LoopRPC()
        payload = self.client(rpc).snapshot(PROJECT)
        self.assertFalse(payload["available"])
        self.assertLessEqual(len(rpc.calls), 100)

    def test_duplicate_thread_ids_are_deduplicated(self):
        root = summary("root")
        worker = summary("worker", parent="root")
        rpc = FakeRPC([root, root], {"root": [worker, worker]},
                      {"root": detail("root"), "worker": detail("worker", parent="root")})
        agents = self.client(rpc).snapshot(PROJECT)["agents"]
        self.assertEqual([a["thread_id"] for a in agents].count("root"), 1)
        self.assertEqual([a["thread_id"] for a in agents].count("worker"), 1)

    def test_unknown_and_malformed_statuses_are_not_counted_as_active(self):
        rpc = FakeRPC([summary("unknown"), summary("broken")], threads={
            "unknown": detail("unknown", status="futureStatus"),
            "broken": {"id": "broken", "status": "active", "model": "gpt-6-luna"},
        })
        agents = self.client(rpc).snapshot(PROJECT)["agents"]
        self.assertTrue(all(a["status"] not in {"active"} for a in agents))

    def test_source_string_and_structured_source_are_normalized_without_preview_fields(self):
        rpc = FakeRPC([summary("r1", source="cli"), summary("r2", source={"kind": "vscode"})],
                      threads={"r1": {**detail("r1"), "title": "private", "preview": "prompt"},
                               "r2": detail("r2")})
        payload = self.client(rpc).snapshot(PROJECT)
        self.assertTrue(payload["available"])
        self.assertNotIn("private", str(payload))
        self.assertNotIn("prompt", str(payload))

    def test_requested_model_and_conflicting_summary_model_are_not_trusted(self):
        root = {**summary("root"), "model": "gpt-requested"}
        rpc = FakeRPC([root], threads={"root": detail("root", model=None)})
        agent = self.client(rpc).snapshot(PROJECT)["agents"][0]
        self.assertIsNone(agent["model_reported"])
        self.assertFalse(agent["model_verified"])

    def test_missing_runtime_model_is_explicitly_absent(self):
        rpc = FakeRPC([summary("root")], threads={"root": detail("root", model=None)})
        agent = self.client(rpc).snapshot(PROJECT)["agents"][0]
        self.assertIsNone(agent["model_reported"])

    def test_read_only_allowlist_and_state_db_only_are_used(self):
        rpc = FakeRPC([summary("root")], {"root": []}, {"root": detail("root")})
        self.client(rpc).snapshot(PROJECT)
        self.assertTrue(rpc.calls)
        self.assertTrue(all(method in {"thread/list", "thread/read"} for method, _ in rpc.calls))
        root_queries = [params for method, params in rpc.calls if method == "thread/list"]
        self.assertTrue(all(params.get("useStateDbOnly") is True for params in root_queries))

    def test_missing_socket_does_not_spawn_process_or_open_database(self):
        with tempfile.TemporaryDirectory() as temporary:
            socket_path = str(Path(temporary) / "absent.sock")
            with patch("subprocess.Popen", side_effect=AssertionError("process started")), \
                 patch("subprocess.run", side_effect=AssertionError("process invoked")):
                payload = RuntimeStatusClient(socket_path=socket_path, timeout=0.01).snapshot(PROJECT)
        self.assertFalse(payload["available"])
        self.assertEqual(payload["agents"], [])


class RuntimeTransportTests(unittest.TestCase):
    def test_existing_socket_transport_handshakes_masks_requests_and_uses_only_read_methods(self):
        fake_socket = FakeWebSocket()
        with patch("socket.socket", return_value=fake_socket):
            payload = RuntimeStatusClient(socket_path="/fake/existing.sock", timeout=0.1).snapshot(PROJECT)
        self.assertTrue(payload["available"])
        self.assertEqual({agent["thread_id"] for agent in payload["agents"]}, {"root"})
        self.assertEqual(fake_socket.connected_path, "/fake/existing.sock")
        self.assertGreater(fake_socket.masked_client_frames, 0)
        self.assertTrue(set(fake_socket.methods) <= {"initialize", "initialized", "thread/list", "thread/read"})
        self.assertTrue(fake_socket.closed_socket)

    def test_invalid_handshake_is_unavailable_without_leaking_server_response(self):
        fake_socket = FakeWebSocket(invalid_accept=True)
        with patch("socket.socket", return_value=fake_socket):
            payload = RuntimeStatusClient(socket_path="/fake/bad-handshake.sock", timeout=0.1).snapshot(PROJECT)
        self.assertFalse(payload["available"])
        self.assertEqual(payload["agents"], [])
        self.assertNotIn("Switching Protocols", str(payload))
        self.assertTrue(fake_socket.closed_socket)

    def test_closed_stream_and_oversized_server_frame_are_unavailable(self):
        for fake_socket in (FakeWebSocket(closed=True), FakeWebSocket(oversized=True)):
            with self.subTest(kind="oversized" if fake_socket.oversized else "closed"):
                with patch("socket.socket", return_value=fake_socket):
                    payload = RuntimeStatusClient(socket_path="/fake/failed.sock", timeout=0.1).snapshot(PROJECT)
                self.assertFalse(payload["available"])
                self.assertEqual(payload["agents"], [])


class ResolveStatusScopeTests(unittest.TestCase):
    def test_valid_environment_session_uuid_is_selected(self):
        self.assertEqual(resolve_status_scope([], {"CODEX_SESSION_ID": SESSION_A}), SESSION_A)

    def test_unambiguous_resume_uuid_is_selected(self):
        self.assertEqual(resolve_status_scope(["resume", SESSION_A], {}), SESSION_A)
        self.assertEqual(str(UUID(resolve_status_scope(["resume", SESSION_A], {}))), SESSION_A)

    def test_ambiguous_or_invalid_session_ids_fall_back_to_project_scope(self):
        self.assertIsNone(resolve_status_scope(["resume", SESSION_A, SESSION_B], {}))
        self.assertIsNone(resolve_status_scope(["resume", "latest"], {}))
        self.assertIsNone(resolve_status_scope([], {"CODEX_SESSION_ID": "not-a-uuid"}))

    def test_explicit_environment_session_wins_without_guessing_resume_arguments(self):
        self.assertEqual(resolve_status_scope(["resume", SESSION_B], {"CODEX_SESSION_ID": SESSION_A}), SESSION_A)


if __name__ == "__main__":
    unittest.main()
