"""Jetson Server, the platform Bloom runs on: its LLM, its settings, its model folder.

Bloom is a front end of Jetson Server like `llm`, the tray or the Hub: it calls the same
functions in Jetson Server's lib/jetson_common.py ("jc") instead of starting its own
llama-server. On an 8 GB board that means one copy of the model in memory, not two.

Bloom borrows the LLM while it is on: `bloom on` loads the model Bloom wants (switching
Jetson Server to it if needed), `bloom off` puts things back as they were. Whether Bloom
started the LLM and which model was set before are kept in a small file, so a crash or a
reboot in between still lets `bloom off` give back exactly what it took.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path
from types import ModuleType

from . import config as cfg

BORROW_FILE = "llm-borrow.json"
# jetson_common's words for the LLM, mapped to the states Garden shows everywhere.
STATES = {"ready": "ready", "loading": "loading", "sleeping": "ready", "off": "missing", "error": "crashed"}
DETAILS = {
    "sleeping": "Jetson Server LLM is asleep; it loads on the first question (10-30 s)",
    "off": "Jetson Server LLM is off (bloom on starts it)",
    "error": "Jetson Server LLM failed; see: llm logs",
}

_jc: ModuleType | None = None


def app_dir() -> Path | None:
    """Jetson Server's install folder: the checkout the `llm` command points into."""
    candidates = [os.environ.get("JETSON_SERVER_DIR", "")]
    llm = Path("~/.local/bin/llm").expanduser()
    if llm.exists():
        candidates.append(str(llm.resolve().parent.parent))
    candidates.append(str(Path("~/jetson-server").expanduser()))
    for candidate in candidates:
        if candidate and (Path(candidate) / "lib" / "jetson_common.py").is_file():
            return Path(candidate)
    return None


def jc() -> ModuleType:
    """jetson_common, imported once from the installed Jetson Server."""
    global _jc
    if _jc is None:
        folder = app_dir()
        if folder is None:
            raise RuntimeError("Jetson Server is not installed; run garden/install.sh")
        sys.path.insert(0, str(folder / "lib"))
        _jc = importlib.import_module("jetson_common")
    return _jc


def installed() -> bool:
    return app_dir() is not None


def connection() -> tuple[str, str]:
    """(base URL, API key) of Jetson Server's llama-server. The key may be empty."""
    settings = jc().load_config()
    return f"http://127.0.0.1:{settings['PORT']}", settings.get("API_KEY", "")


def wanted_model(config: dict) -> str | None:
    """The file in Jetson Server's model folder that Bloom should run, or None if none fits."""
    names = [model["name"] for model in jc().list_models()]
    chosen = Path(config["llm"]["model"]).name if config["llm"]["model"] else ""
    for name in ([chosen] if chosen else []) + list(cfg.PREFERRED_LLM_MODELS):
        if name in names:
            return name
    return None


def state() -> tuple[str, str]:
    """(Garden state, detail) of the LLM, without waking a sleeping one."""
    word = jc().health()
    model = jc().load_config()["MODEL"]
    return STATES.get(word, "crashed"), DETAILS.get(word, f"Jetson Server LLM, {model}")


def _borrow_path(config: dict) -> Path:
    return cfg.data_dir(config) / BORROW_FILE


def borrow(config: dict) -> str:
    """Make the LLM run Bloom's model. Returns a sentence for the status line."""
    lib = jc()
    path = _borrow_path(config)
    record = json.loads(path.read_text()) if path.is_file() else {}
    was_running = lib.health() in ("ready", "loading")
    current = lib.load_config()["MODEL"]
    model = wanted_model(config)
    if model is None:
        detail = f"none of {', '.join(cfg.PREFERRED_LLM_MODELS)} is in Jetson Server's model folder; using {current}"
        model = current
    else:
        detail = f"Jetson Server LLM, {model}"
    if model != current:
        lib.switch_model(model)          # restarts the LLM if it was running
        record.setdefault("previous_model", current)
    if not was_running:
        lib.start()
        record.setdefault("started", True)
    if record:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record) + "\n")
    return detail


def give_back(config: dict) -> str:
    """Undo borrow(): stop the LLM if Bloom started it, restore the model it replaced.
    Returns what was done, in words, or "" when Bloom had borrowed nothing."""
    path = _borrow_path(config)
    if not path.is_file():
        return ""
    record = json.loads(path.read_text() or "{}")
    lib = jc()
    done = []
    if record.get("started"):
        lib.stop()
        done.append("stopped the LLM Bloom had started")
    previous = record.get("previous_model")
    if previous and previous in [model["name"] for model in lib.list_models()]:
        lib.set_config(MODEL=previous)
        if lib.is_active():
            lib.restart()
        done.append(f"set Jetson Server back to {previous}")
    if not record.get("started"):
        done.append("left the LLM running, as it was before Bloom")
    path.unlink(missing_ok=True)
    return "; ".join(done)
