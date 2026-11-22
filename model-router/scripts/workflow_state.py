"""Operational workflow state, independent of optional telemetry."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3


def digest(value):
    try:
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                         allow_nan=False).encode()).hexdigest()
    except (ValueError, TypeError):
        raise ValueError("invalid_workflow_data") from None


def initial(plan_digest, policy_digest):
    return {"version": 1, "plan_digest": plan_digest, "policy_digest": policy_digest,
            "calls": 0, "transitions": 0, "pending": None, "outcomes": {},
            "attempts": {}, "retry": None, "blocked": None}


class State:
    def __init__(self, path, plan_digest, policy_digest=None, *, readonly=False):
        self.db = None
        self.plan_digest, self.policy_digest = plan_digest, policy_digest
        self.readonly = readonly
        path = Path(path)
        try:
            if readonly and not path.exists():
                self.data = initial(plan_digest, policy_digest)
                return
            existed = path.exists()
            if existed and (path.is_symlink() or not path.is_file() or path.stat().st_size == 0):
                raise ValueError("invalid_state")
            uri = path.absolute().as_uri() + ("?mode=ro" if readonly else "?mode=rwc")
            self.db = sqlite3.connect(uri, uri=True, timeout=10)
            self.db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
            if not existed:
                self.db.execute("CREATE TABLE workflow (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
                self.data = initial(plan_digest, policy_digest)
                self.checkpoint()
                self.db.execute("BEGIN IMMEDIATE")
            else:
                row = self.db.execute("SELECT data FROM workflow WHERE id=1").fetchone()
                if row is None:
                    raise ValueError("invalid_state")
                self.data = json.loads(row[0])
                self.validate()
        except (sqlite3.Error, OSError, ValueError, TypeError, KeyError):
            self.close()
            raise ValueError("invalid_or_incompatible_state") from None

    def validate(self):
        data = self.data
        if not isinstance(data, dict) or set(data) != set(initial(None, None)):
            raise ValueError("invalid_state")
        if data["version"] != 1 or data["plan_digest"] != self.plan_digest:
            raise ValueError("state_plan_mismatch")
        if self.policy_digest is not None and data["policy_digest"] != self.policy_digest:
            raise ValueError("state_policy_mismatch")
        for key in ("calls", "transitions"):
            if type(data[key]) is not int or data[key] < 0:
                raise ValueError("invalid_state")
        for key in ("outcomes", "attempts"):
            if not isinstance(data[key], dict):
                raise ValueError("invalid_state")
        if any(type(n) is not int or n < 1 for n in data["attempts"].values()):
            raise ValueError("invalid_state")
        if sum(data["attempts"].values()) != data["transitions"]:
            raise ValueError("invalid_state")
        if data["blocked"] is not None and not isinstance(data["blocked"], str):
            raise ValueError("invalid_state")
        for key in ("pending", "retry"):
            if data[key] is not None and not isinstance(data[key], dict):
                raise ValueError("invalid_state")
        if data["pending"] is not None:
            p = data["pending"]
            if (not isinstance(p.get("reservation"), str) or p.get("phase") not in ("selecting", "ready")
                    or not isinstance(p.get("step_id"), str) or not isinstance(p.get("selected_id"), str)
                    or not isinstance(p.get("result"), dict)):
                raise ValueError("invalid_state")
        if data["retry"] is not None and set(data["retry"]) != {"step_id", "selected_id"}:
            raise ValueError("invalid_state")

    def save(self):
        if self.readonly:
            raise ValueError("readonly_state")
        self.db.execute("INSERT OR REPLACE INTO workflow VALUES (1,?)",
                        (json.dumps(self.data, allow_nan=False, separators=(",", ":")),))

    def checkpoint(self):
        self.save()
        self.db.commit()

    def resume(self):
        self.db.execute("BEGIN IMMEDIATE")
        self.data = json.loads(self.db.execute("SELECT data FROM workflow WHERE id=1").fetchone()[0])
        self.validate()

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None
