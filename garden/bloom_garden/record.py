"""Every model call, kept as one JSON line, for building a fine-tuning set later.

`calls.jsonl` in the data directory holds what the model was given and what it wrote.
A person who finds a question strange flags it; the flag is one more line that names
the call. Nothing is rewritten, so the file can be read while Garden runs.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path


class Recorder:
    def __init__(self, path: Path, enabled: bool = True) -> None:
        self.path = path
        self.enabled = enabled
        self.lock = threading.Lock()
        self.last: dict[str, dict] = {}     # device -> the last question it was shown

    def _append(self, line: dict) -> None:
        if not self.enabled:
            return
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = not self.path.exists()
            with self.path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(line, ensure_ascii=False) + "\n")
            if new:
                try:
                    self.path.chmod(0o600)
                except OSError:
                    pass

    def call(self, *, kind: str, device: str, session: str, provider: str, model: str,
             messages: list[dict], reply: str, ms: int, complete: bool = True) -> str:
        """kind: turn (free reflection) | keywords | question | depth."""
        line = {
            "type": "call", "id": uuid.uuid4().hex[:12], "time": time.time(), "kind": kind,
            "device": device, "session": session, "provider": provider, "model": model,
            "messages": messages, "reply": reply, "ms": ms, "complete": complete,
        }
        self._append(line)
        if kind == "turn" or (kind == "question" and complete):   # cut short: it was never shown
            self.last[device] = line
        return line["id"]

    def flag(self, device: str, note: str = "") -> dict | None:
        """Mark the last question shown on this device as one the person rejects."""
        line = self.last.get(device)
        if line is None:
            return None
        self._append({"type": "flag", "time": time.time(), "call": line["id"], "device": device,
                      "session": line["session"], "reply": line["reply"], "note": note[:300]})
        return {"call": line["id"], "reply": line["reply"]}

    def count(self) -> dict:
        """Calls and flags in the file. The dashboard asks every two seconds, so the file is only
        read again when it has changed."""
        try:
            stat = self.path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            stamp = None
        if stamp is not None and getattr(self, "_counted", (None, None))[0] == stamp:
            return dict(self._counted[1])
        result = self._count()
        self._counted = (stamp, result)
        return dict(result)

    def _count(self) -> dict:
        calls = flags = 0
        try:
            with self.path.open(encoding="utf-8") as file:
                for text in file:
                    calls += '"type": "call"' in text
                    flags += '"type": "flag"' in text
        except OSError:
            pass
        return {"calls": calls, "flags": flags, "path": str(self.path), "enabled": self.enabled}
