"""Bloom's settings as Jetson Control's Apps page reads and changes them (bloom app ...)."""

import json
import tempfile
import unittest
from pathlib import Path

from bloom_garden import app_settings
from bloom_garden import config as cfg

MODELS = ["Qwen3.5-4B-Q4_K_M.gguf", "other.gguf"]


class AppSettingsTest(unittest.TestCase):
    def test_info_lists_values_and_model_choices(self):
        items = {x["key"]: x for x in app_settings.settings(cfg.merge(cfg.DEFAULTS, {}), MODELS)}
        self.assertEqual(items["wpm"]["value"], 270)
        self.assertEqual(items["llm.model"]["value"], "")
        self.assertEqual(items["llm.model"]["choices"][0], ["", "Automatic (Qwen3.5-4B-Q4_K_M)"])
        self.assertIn(["other.gguf", "other"], items["llm.model"]["choices"])
        json.dumps(items)   # what `bloom app info` prints must be JSON

    def test_parse_checks_each_type(self):
        self.assertEqual(app_settings.parse("wpm", "300", MODELS), 300)
        self.assertIs(app_settings.parse("record_calls", "off", MODELS), False)
        self.assertEqual(app_settings.parse("llm.model", "other.gguf", MODELS), "other.gguf")
        self.assertEqual(app_settings.parse("opening", "  Hello\n there ", MODELS), "Hello there")
        for key, text in (("wpm", "5"), ("wpm", "fast"), ("record_calls", "yes"),
                          ("llm.model", "missing.gguf"), ("opening", ""), ("port", "1")):
            with self.assertRaises(ValueError):
                app_settings.parse(key, text, MODELS)

    def test_save_keeps_the_rest_of_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "garden.json"
            path.write_text(json.dumps({"upload_token": "t", "llm": {"temperature": 0.5}}))
            app_settings.save("llm.model", "other.gguf", path)
            app_settings.save("wpm", 300, path)
            self.assertEqual(json.loads(path.read_text()),
                             {"upload_token": "t", "llm": {"temperature": 0.5, "model": "other.gguf"}, "wpm": 300})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
