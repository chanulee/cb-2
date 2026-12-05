"""Bloom borrowing Jetson Server's LLM: on puts Bloom's model in, off puts things back."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bloom_garden import config as cfg
from bloom_garden import jetson


class FakeJC:
    def __init__(self, model: str, health: str, models: list[str]) -> None:
        self.settings = {"MODEL": model, "PORT": "8080", "API_KEY": "sk-test"}
        self.word = health
        self.models = models
        self.calls: list[str] = []

    def load_config(self):
        return dict(self.settings)

    def list_models(self):
        return [{"name": name} for name in self.models]

    def health(self):
        return self.word

    def is_active(self):
        return self.word in ("ready", "loading")

    def switch_model(self, name):
        self.settings["MODEL"] = name
        self.calls.append(f"switch {name}")

    def set_config(self, **values):
        self.settings.update(values)
        self.calls.append(f"set {values}")

    def start(self):
        self.word = "loading"
        self.calls.append("start")

    def stop(self):
        self.word = "off"
        self.calls.append("stop")

    def restart(self):
        self.calls.append("restart")


QWEN, GEMMA = "Qwen3.5-4B-Q4_K_M.gguf", "gemma-4-E2B-it-Q4_K_M.gguf"


class BorrowTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.config = cfg.merge(cfg.DEFAULTS, {"data_dir": self.folder.name})

    def tearDown(self) -> None:
        self.folder.cleanup()

    def run_with(self, fake: FakeJC):
        return mock.patch.object(jetson, "jc", return_value=fake)

    def test_off_llm_with_other_model_is_switched_started_and_restored(self) -> None:
        fake = FakeJC(GEMMA, "off", [GEMMA, QWEN])
        with self.run_with(fake):
            self.assertIn(QWEN, jetson.borrow(self.config))
            self.assertEqual(fake.settings["MODEL"], QWEN)
            self.assertEqual(fake.word, "loading")
            jetson.give_back(self.config)
        self.assertEqual(fake.settings["MODEL"], GEMMA)
        self.assertEqual(fake.word, "off")
        self.assertFalse((Path(self.folder.name) / jetson.BORROW_FILE).exists())

    def test_running_llm_with_right_model_is_left_alone(self) -> None:
        fake = FakeJC(QWEN, "ready", [QWEN])
        with self.run_with(fake):
            jetson.borrow(self.config)
            jetson.give_back(self.config)
        self.assertEqual(fake.calls, [])
        self.assertEqual(fake.word, "ready")

    def test_running_llm_is_not_stopped_on_give_back(self) -> None:
        fake = FakeJC(GEMMA, "ready", [GEMMA, QWEN])
        with self.run_with(fake):
            jetson.borrow(self.config)
            jetson.give_back(self.config)
        self.assertNotIn("stop", fake.calls)
        self.assertEqual(fake.settings["MODEL"], GEMMA)
        self.assertIn("restart", fake.calls)

    def test_second_borrow_keeps_the_first_record(self) -> None:
        """A crash between on and off must not make Bloom forget what it changed."""
        fake = FakeJC(GEMMA, "off", [GEMMA, QWEN])
        with self.run_with(fake):
            jetson.borrow(self.config)
            jetson.borrow(self.config)
            jetson.give_back(self.config)
        self.assertEqual(fake.settings["MODEL"], GEMMA)
        self.assertEqual(fake.word, "off")

    def test_missing_model_uses_what_is_set(self) -> None:
        other = "some-other-model.gguf"
        fake = FakeJC(other, "off", [other])
        with self.run_with(fake):
            self.assertIn("using " + other, jetson.borrow(self.config))
        self.assertEqual(fake.settings["MODEL"], other)

    def test_give_back_without_borrow_does_nothing(self) -> None:
        fake = FakeJC(GEMMA, "ready", [GEMMA])
        with self.run_with(fake):
            jetson.give_back(self.config)
        self.assertEqual(fake.calls, [])


if __name__ == "__main__":
    unittest.main()
