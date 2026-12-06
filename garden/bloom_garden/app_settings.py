"""Bloom's settings as Jetson Control shows them (`bloom app info|set|run`).

Jetson Server lists apps from ~/.config/jetson-server/apps.d/*.json. Bloom's entry names its
`bloom` command, and Jetson Control asks it:

  bloom app info              JSON: version, a status line, the settings and the actions
  bloom app set KEY VALUE     change one setting in ~/.config/bloom/garden.json
  bloom app run ACTION        restart, update (the last line printed is shown to the user)

Only the settings listed here can be changed this way; garden.json can hold more.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import config as cfg

# key (dotted into garden.json), label, type, hint, extra
SETTINGS: list[dict] = [
    {"key": "llm.model", "label": "Model", "type": "choice",
     "hint": "Which model in Jetson Server's model folder Bloom loads"},
    {"key": "wpm", "label": "Words per minute", "type": "number", "min": 100, "max": 600, "step": 10,
     "hint": "How fast the Pond's word stream runs"},
    {"key": "breath_seconds", "label": "Pause before the next prompt", "type": "number",
     "min": 0, "max": 60, "step": 1, "hint": "Shortest pause, in seconds, after the person speaks"},
    {"key": "opening", "label": "Opening line", "type": "text",
     "hint": "What the Pond shows before the first turn"},
    {"key": "session_idle_minutes", "label": "End a session after (minutes)", "type": "number",
     "min": 1, "max": 240, "step": 1, "hint": "Minutes without a word before a session ends"},
    {"key": "record_calls", "label": "Keep model calls", "type": "switch",
     "hint": "Saves every question and answer in calls.jsonl, to train a local model later"},
    {"key": "firmware.auto_install", "label": "Ponds update themselves", "type": "switch",
     "hint": "A Pond installs a new build by itself at its next check-in"},
]

ACTIONS: list[dict] = [
    {"id": "restart", "label": "Restart", "hint": "Off and on again, to use changed settings (10-30 s)"},
    {"id": "update", "label": "Update", "hint": "Install the newest Bloom release, if there is one",
     "confirm": "Install the newest Bloom if there is one? Bloom restarts if it is on."},
    {"id": "logs", "label": "Log", "hint": "Garden's log, as it is written", "terminal": ["logs", "-f"]},
]


def _get(config: dict, key: str):
    value = config
    for part in key.split("."):
        value = value[part]
    return value


def _spec(key: str) -> dict:
    for spec in SETTINGS:
        if spec["key"] == key:
            return spec
    raise ValueError(f"Bloom has no setting called {key}.")


def model_choices(models: list[str]) -> list[list[str]]:
    """[value, label] pairs: "" lets Bloom pick the first of its preferred models that is installed."""
    pick = next((m for m in cfg.PREFERRED_LLM_MODELS if m in models), None)
    auto = "Automatic" + (f" ({pick.replace('.gguf', '')})" if pick else "")
    return [["", auto]] + [[m, m.replace(".gguf", "")] for m in models]


def settings(config: dict, models: list[str]) -> list[dict]:
    out = []
    for spec in SETTINGS:
        item = dict(spec, value=_get(config, spec["key"]))
        if spec["key"] == "llm.model":
            item["value"] = Path(item["value"]).name if item["value"] else ""
            item["choices"] = model_choices(models)
        out.append(item)
    return out


def parse(key: str, text: str, models: list[str]):
    """The value to store for `bloom app set KEY TEXT`; ValueError with a readable reason."""
    spec = _spec(key)
    kind = spec["type"]
    if kind == "switch":
        if text not in ("on", "off"):
            raise ValueError("Use on or off.")
        return text == "on"
    if kind == "number":
        try:
            number = float(text)
        except ValueError:
            raise ValueError(f"{spec['label']} must be a number.") from None
        if not spec["min"] <= number <= spec["max"]:
            raise ValueError(f"{spec['label']} must be between {spec['min']} and {spec['max']}.")
        return int(number) if float(spec["step"]).is_integer() else number
    if kind == "choice":
        allowed = [value for value, _label in model_choices(models)]
        if text not in allowed:
            raise ValueError(f"{text} is not in Jetson Server's model folder.")
        return text
    text = " ".join(text.split())
    if not text or len(text) > 200:
        raise ValueError(f"{spec['label']} must be 1 to 200 characters.")
    return text


def save(key: str, value, path: Path = cfg.CONFIG_PATH) -> None:
    """Write one setting into the user's garden.json, keeping everything else in it."""
    stored = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    node = stored
    *parents, last = key.split(".")
    for part in parents:
        node = node.setdefault(part, {})
    node[last] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(stored, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
