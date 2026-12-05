"""Bloom's own updates, the same scheme as Jetson Server: git from GitHub, fast-forward only.

Releases are tags named v1.2.3 (pond-v* tags are Pond firmware, not Bloom releases); until the
first tag exists, new commits on origin/main count as the update. Used by the `bloom` command and
by Garden's dashboard, so both say and do the same thing.

A copy that was put on the Jetson without git (mac/bloom deploy copies files) has nothing to
fast-forward. Updating such a copy turns it into a checkout of the newest release once; settings
(~/.config/bloom) and reflections (~/.local/share/bloom) live outside the folder and are kept.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

GARDEN_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = GARDEN_DIR.parent
REMOTE = "https://github.com/chanulee/cb-2.git"
UPDATE_UNIT = "bloom-update"


def git(*args: str, timeout: int = 120) -> tuple[int, str, str]:
    try:
        result = subprocess.run(["git", "-C", str(REPO_DIR), *args], capture_output=True, text=True,
                                timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, "", str(error)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def is_checkout() -> bool:
    return (REPO_DIR / ".git").exists()


def version() -> str:
    if not is_checkout():
        return "copied, not installed with git"
    code, out, _ = git("describe", "--tags", "--match", "v[0-9]*", "--always", "--dirty")
    return out if code == 0 else "unknown"


def _target() -> str:
    _, tags, _ = git("tag", "-l", "v[0-9]*", "--sort=-v:refname")
    return tags.splitlines()[0] if tags else "origin/main"


def check(fetch: bool = True) -> dict:
    """{"current", "target", "available", "notes", "error", "adopt"}. adopt: this copy has no git
    history, and the update replaces its files with the newest release."""
    info = {"current": version(), "target": None, "available": False, "notes": "", "error": None, "adopt": False}
    if not is_checkout():
        info.update(adopt=True, available=True, target="the newest release",
                    notes="  - This copy was put here from a Mac, so its version is unknown. Updating replaces "
                          "it with the newest release. Settings and reflections are kept.")
        return info
    if fetch:
        code, _, err = git("fetch", "--quiet", "--tags", "origin")
        if code:
            info["error"] = "could not reach the repository: " + err[-300:]
            return info
    target = info["target"] = _target()
    code, _, err = git("merge-base", "--is-ancestor", target, "HEAD")
    if code not in (0, 1):
        info["error"] = f"can't compare with {target}: " + (err[-300:] or f"git exit {code}")
        return info
    info["available"] = code == 1
    if info["available"]:
        info["notes"] = git("log", "--no-merges", "--format=  - %s", f"HEAD..{target}")[1][:3000]
    return info


def adopt() -> str:
    """Turn a copied folder into a checkout of the newest release. Files of the release replace
    the copies; anything else in the folder stays. Raises RuntimeError with a readable reason."""
    steps = (("init", "--quiet", "--initial-branch", "main"), ("remote", "add", "origin", REMOTE),
             ("fetch", "--quiet", "--tags", "origin"))
    for step in steps:
        code, _, err = git(*step)
        if code:
            shutil.rmtree(REPO_DIR / ".git", ignore_errors=True)    # leave the copy as it was
            raise RuntimeError("could not get the release: " + err[-300:])
    target = _target()
    code, _, err = git("checkout", "--quiet", "--force", "-B", "main", target)
    if code:
        shutil.rmtree(REPO_DIR / ".git", ignore_errors=True)
        raise RuntimeError("could not put the release in place: " + err[-300:])
    git("branch", "--quiet", "--set-upstream-to", "origin/main", "main")
    return target


def install() -> dict:
    """Install the newest release. {"updated": bool, "from", "to", "changed": [paths], "message"}.
    Raises RuntimeError with a readable reason when it can't; nothing is changed then."""
    if not is_checkout():
        target = adopt()
        return {"updated": True, "from": "a copy", "to": version(), "changed": [],
                "message": f"Installed {target}. From now on updates only bring what changed."}
    info = check()
    if info["error"]:
        raise RuntimeError(info["error"])
    if not info["available"]:
        return {"updated": False, "from": info["current"], "to": info["current"], "changed": [],
                "message": f"Bloom is up to date ({info['current']})."}
    if git("status", "--porcelain", "--untracked-files=no")[1]:
        raise RuntimeError(f"{REPO_DIR} has local changes; commit or stash them first (git status)")
    old = git("rev-parse", "HEAD")[1]
    code, _, err = git("merge", "--ff-only", info["target"])
    if code:
        raise RuntimeError("update failed (local commits?): " + err[-500:])
    changed = git("diff", "--name-only", old, "HEAD")[1].splitlines()
    return {"updated": True, "from": info["current"], "to": version(), "changed": changed,
            "message": f"Updated to {version()}."}


def start(bloom: Path | None = None) -> str:
    """Run `bloom update` as its own systemd job, so it outlives Garden, which the update restarts.
    Returns a sentence; raises RuntimeError with a readable reason when it can't start."""
    bloom = bloom or GARDEN_DIR / "bin" / "bloom"
    if is_checkout() and git("status", "--porcelain", "--untracked-files=no")[1]:
        raise RuntimeError(f"{REPO_DIR} has local changes; commit or stash them first (git status)")
    try:
        result = subprocess.run(["systemd-run", "--user", "--collect", "--quiet", "--unit", UPDATE_UNIT,
                                 str(bloom), "update"], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"could not start the update: {error}") from None
    if result.returncode:
        raise RuntimeError("could not start the update" + (
            " (one is already running)" if "exists" in result.stderr else ": " + result.stderr.strip()[-200:]))
    return "Updating. Garden restarts when it is done."
