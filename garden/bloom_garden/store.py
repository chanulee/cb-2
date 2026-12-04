"""The tree on disk: branches, and the sessions that grew each one.

A branch is one concern the person keeps returning to. It is named with the Focus
they picked in its first session, in their own words. Each finished session adds one
node to its branch: the date, the Focus, the closing sentence exactly as spoken, and
the depth reached. Nothing is written until a session is finished.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path

FORMAT = 1


class Tree:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = threading.Lock()
        self.data: dict = {"format": FORMAT, "branches": []}
        if path.is_file():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("branches"), list):
                self.data = loaded

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(temporary, self.path)
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def branch(self, branch_id: str) -> dict | None:
        with self.lock:
            for branch in self.data["branches"]:
                if branch["id"] == branch_id:
                    return json.loads(json.dumps(branch))
        return None

    def last_session(self, branch_id: str) -> dict | None:
        branch = self.branch(branch_id)
        return branch["sessions"][-1] if branch and branch["sessions"] else None

    def add_session(self, branch_id: str | None, name: str, session: dict) -> str:
        """Append a finished session; a missing branch id sprouts a new branch."""
        with self.lock:
            target = next((b for b in self.data["branches"] if b["id"] == branch_id), None)
            if target is None:
                target = {"id": uuid.uuid4().hex[:8], "name": name, "created": time.time(), "sessions": []}
                self.data["branches"].append(target)
            target["sessions"].append(session)
            self._save()
            return target["id"]

    def delete_branch(self, branch_id: str) -> bool:
        with self.lock:
            before = len(self.data["branches"])
            self.data["branches"] = [b for b in self.data["branches"] if b["id"] != branch_id]
            if len(self.data["branches"]) == before:
                return False
            self._save()
            return True

    def summary(self) -> list[dict]:
        """What the tree screen draws: no transcripts, most recently used branch first."""
        with self.lock:
            branches = [
                {
                    "id": branch["id"], "name": branch["name"], "created": branch["created"],
                    "sessions": [
                        {key: session.get(key) for key in ("id", "date", "focus", "closing", "depth")}
                        for session in branch["sessions"]
                    ],
                }
                for branch in self.data["branches"]
            ]
        branches.sort(key=lambda b: b["sessions"][-1]["date"] if b["sessions"] else b["created"], reverse=True)
        return branches
