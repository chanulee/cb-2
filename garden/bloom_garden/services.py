"""What Garden needs running: the LLM (borrowed from Jetson Server), whisper-server, mDNS advert.

whisper-server and the advert are child processes, so they live exactly as long as Garden
(systemd stops the whole group with `bloom off`). The LLM is Jetson Server's: Garden asks for
it on start and gives it back on stop, see jetson.py."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import urlopen

from . import config as cfg
from . import jetson

MDNS_SERVICE = "_bloom._tcp"


def healthy(url: str, timeout: float = 0.5) -> bool:
    """True when a llama.cpp or whisper.cpp server answers at this base URL."""
    try:
        with urlopen(f"{url.rstrip('/')}/health", timeout=timeout) as response:
            return response.status == 200
    except (URLError, OSError, ValueError):
        return False


class Service:
    """One local model server. Adopts a server that is already running on its port."""

    def __init__(self, name: str, url: str) -> None:
        self.name = name
        self.url = url.rstrip("/")
        self.process: subprocess.Popen | None = None
        self.command: list[str] = []
        self.detail = ""
        self.log: deque[str] = deque(maxlen=80)
        self.lock = threading.Lock()

    def _pump(self, process: subprocess.Popen) -> None:
        assert process.stdout is not None
        for line in process.stdout:
            self.log.append(line.rstrip())

    def start(self, command: list[str], detail: str) -> None:
        with self.lock:
            self.detail = detail
            if self.process and self.process.poll() is None:
                return
            if healthy(self.url):
                self.detail = f"using the server already running at {self.url}"
                return
            self.command = command
            self.log.clear()
            self.process = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, start_new_session=True,
            )
            threading.Thread(target=self._pump, args=(self.process,), daemon=True).start()

    def stop(self) -> None:
        with self.lock:
            process, self.process = self.process, None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)

    def state(self) -> str:
        """ready | loading | crashed | missing"""
        if healthy(self.url):
            return "ready"
        if self.process is None:
            return "missing"
        return "loading" if self.process.poll() is None else "crashed"

    def status(self) -> dict:
        return {"state": self.state(), "detail": self.detail, "log": list(self.log)[-12:]}


def stt_command(config: dict, binary: Path, model: Path) -> list[str]:
    address = urlparse(config["stt"]["url"])
    return [
        str(binary), "-m", str(model),
        "--host", address.hostname or "127.0.0.1", "--port", str(address.port or 8091),
        "-l", config["language"], "-t", str(min(os.cpu_count() or 4, 4)),
        *map(str, config["stt"]["extra_args"]),
    ]


class Advert:
    """Publishes `_bloom._tcp` so Pond finds Garden without an IP address."""

    def __init__(self) -> None:
        self.process: subprocess.Popen | None = None
        self.detail = "not started"

    def start(self, port: int) -> None:
        tool = shutil.which("avahi-publish-service") or shutil.which("avahi-publish")
        if tool is None:
            self.detail = "avahi-utils is not installed; enter Garden's IP in Pond settings"
            return
        command = [tool, "Bloom Garden", MDNS_SERVICE, str(port), "path=/api/hello"]
        if tool.endswith("avahi-publish"):
            command.insert(1, "-s")
        self.process = subprocess.Popen(
            command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True
        )
        self.detail = f"advertising {MDNS_SERVICE} on port {port}"

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
        self.process = None

    def status(self) -> dict:
        running = self.process is not None and self.process.poll() is None
        return {"state": "ready" if running else "missing", "detail": self.detail}


class Services:
    def __init__(self, config: dict, mock: bool = False) -> None:
        self.config = config
        self.mock = mock
        self.llm_detail = ""
        if self.provider() == "jetson-server" and not mock and jetson.installed():
            config["llm"]["url"], config["llm"]["api_key"] = jetson.connection()
        self.llm = Service("llm", config["llm"]["url"])
        self.stt = Service("stt", config["stt"]["url"])
        self.advert = Advert()

    def provider(self) -> str:
        return self.config["llm"].get("provider", "jetson-server")

    def start(self) -> None:
        self.advert.start(int(self.config["port"]))
        if self.mock:
            self.llm.detail = self.stt.detail = "mock mode: no model is loaded"
            return
        self.start_llm()
        self.start_stt()

    def start_llm(self) -> None:
        if self.provider() != "jetson-server":
            return                          # gemini, or a server something else runs
        try:
            self.llm_detail = jetson.borrow(self.config)
        except (RuntimeError, OSError, ValueError) as error:
            self.llm_detail = f"could not start Jetson Server's LLM: {error}"

    def start_stt(self) -> None:
        binary, model = cfg.find_stt(self.config)
        if binary is None or model is None:
            self.stt.detail = f"{'whisper-server' if binary is None else 'a model file'} not found; run garden/install.sh"
            if healthy(self.stt.url):
                self.stt.detail = f"using the server already running at {self.stt.url}"
            return
        self.stt.start(stt_command(self.config, binary, model), model.name)
        threading.Thread(target=self.warm_stt, daemon=True).start()

    def warm_stt(self, wait_seconds: float = 90) -> None:
        """Run one second of silence through whisper once it is up. The first transcription
        sets up the GPU (3.9 s for the first real turn on the Jetson, 0.9 s for every later
        one); this moves that wait to before anyone speaks."""
        from .pipeline import SAMPLE_RATE, pcm_to_wav, transcribe

        deadline = time.monotonic() + wait_seconds
        while not healthy(self.stt.url):
            if time.monotonic() > deadline or self.stt.process is None:
                return
            time.sleep(1)
        try:
            transcribe(self.config, pcm_to_wav(bytes(SAMPLE_RATE * 2)))
        except (OSError, RuntimeError, ValueError):
            pass    # the first real turn then pays for it, as before

    def restart_models(self) -> None:
        self.stt.stop()
        if self.provider() == "jetson-server" and jetson.installed():
            jetson.jc().restart()
        self.start_stt()

    def stop(self) -> None:
        self.stt.stop()
        self.advert.stop()
        if self.provider() == "jetson-server" and not self.mock and jetson.installed():
            try:
                done = jetson.give_back(self.config)
                if done:
                    print(f"Gave the LLM back to Jetson Server: {done}", flush=True)
            except (RuntimeError, OSError, ValueError) as error:
                print(f"Could not give the LLM back to Jetson Server: {error}", flush=True)

    def remote_llm(self) -> bool:
        return self.provider() == "gemini"

    def llm_status(self) -> dict:
        if self.provider() == "gemini":
            gemini = self.config["gemini"]
            if not gemini["api_key"]:
                return {"state": "missing", "detail": "Gemini is chosen but no API key is set (mac/bloom key)", "log": []}
            return {"state": "ready", "log": [],
                    "detail": f"Gemini API, {gemini['model']}: what is said leaves this network as text"}
        if self.provider() == "jetson-server":
            if not jetson.installed():
                return {"state": "missing", "detail": "Jetson Server is not installed; run garden/install.sh", "log": []}
            state, detail = jetson.state()
            if state == "ready" and self.llm_detail:
                detail = self.llm_detail
            return {"state": state, "detail": detail, "log": []}
        state = "ready" if healthy(self.llm.url) else "missing"
        return {"state": state, "detail": f"OpenAI-compatible server at {self.llm.url}", "log": []}

    def status(self) -> dict:
        if self.mock:
            mock = {"state": "ready", "detail": "mock mode: no model is loaded", "log": []}
            return {"llm": mock, "stt": mock, "discovery": self.advert.status(), "mock": True}
        return {
            "llm": self.llm_status(), "stt": self.stt.status(),
            "discovery": self.advert.status(), "mock": False,
        }


def json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
