"""The hosted model (Gemini's OpenAI-compatible endpoint) and the record of model calls."""

import json
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from test_garden import events, request, serve  # sets BLOOM_CONFIG before bloom_garden loads

from bloom_garden import config as cfg
from bloom_garden import pipeline, server
from bloom_garden.record import Recorder
from bloom_garden.services import Services


class FakeGemini(BaseHTTPRequestHandler):
    seen: list = []
    refuse_schema = False

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeGemini.seen.append((self.path, self.headers.get("Authorization"), body))
        if FakeGemini.refuse_schema and body.get("response_format", {}).get("type") == "json_schema":
            out = json.dumps([{"error": {"code": 400, "message": "schema not supported"}}]).encode()
            self.send_response(400)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for piece in ('{"depth_score": 30, ', '"question": "Why did I say yes?"}'):
            self.wfile.write(f"data: {json.dumps({'choices': [{'delta': {'content': piece}}]})}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, *args):
        pass


class GeminiTests(unittest.TestCase):
    def setUp(self):
        httpd, base = serve(FakeGemini)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        FakeGemini.seen, FakeGemini.refuse_schema = [], False
        self.config = cfg.merge(cfg.DEFAULTS, {
            "llm": {"provider": "gemini"}, "gemini": {"api_key": "test-key", "url": base + "/v1beta/openai"}})

    def test_request_goes_to_the_hosted_endpoint_with_the_key(self):
        schema = {"type": "object", "properties": {"question": {"type": "string"}}}
        reply = "".join(pipeline.complete_json(self.config, "system", "user", schema, 110))
        self.assertEqual(json.loads(reply)["question"], "Why did I say yes?")
        path, key, body = FakeGemini.seen[0]
        self.assertEqual((path, key), ("/v1beta/openai/chat/completions", "Bearer test-key"))
        self.assertEqual((body["model"], body["reasoning_effort"]), ("gemini-3.8-flash", "minimal"))
        self.assertEqual(body["max_tokens"], 110 + pipeline.THINKING_ROOM)
        self.assertNotIn("chat_template_kwargs", body)      # llama.cpp-only fields stay home

    def test_a_refused_schema_falls_back_to_plain_json(self):
        FakeGemini.refuse_schema = True
        schema = {"type": "object", "properties": {"question": {"type": "string"}}}
        reply = "".join(pipeline.complete_json(self.config, "system", "user", schema, 110))
        self.assertIn("Why did I say yes?", reply)
        second = FakeGemini.seen[1][2]
        self.assertEqual(second["response_format"], {"type": "json_object"})
        self.assertIn('"question"', second["messages"][0]["content"])

    def test_a_missing_key_is_said_plainly_and_nothing_is_sent(self):
        self.config["gemini"]["api_key"] = ""
        with self.assertRaisesRegex(RuntimeError, "no Gemini API key"):
            list(pipeline.stream_chat(self.config, [{"role": "user", "content": "hello"}]))
        self.assertEqual(FakeGemini.seen, [])
        self.assertEqual(Services(self.config).llm_status()["state"], "missing")

    def test_with_a_key_the_model_counts_as_ready_and_no_local_server_is_wanted(self):
        services = Services(self.config)
        self.assertEqual(services.llm_status()["state"], "ready")
        self.assertNotIn("test-key", json.dumps(services.status()))


class RecordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = Path(tempfile.mkdtemp(prefix="bloom-data-"))
        cls.garden = server.Garden(cfg.merge(cfg.load(), {"data_dir": str(cls.data)}), mock=True)

        class Handler(server.Handler):
            garden = cls.garden

            def log_message(self, *args):
                pass

        cls.httpd, cls.base = serve(Handler)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def lines(self) -> list[dict]:
        return [json.loads(line) for line in (self.data / "calls.jsonl").read_text().splitlines()]

    def test_a_session_is_recorded_and_a_question_can_be_flagged(self):
        pond = {"X-Bloom-Device": "pond-rec", "Content-Type": "application/json"}
        status, _ = request(self.base, "POST", "/api/flag", b"{}", pond)
        self.assertEqual(status, 404)                       # nothing shown yet
        request(self.base, "POST", "/api/session/start", b'{"branch": null}', pond)
        _, data = request(self.base, "POST", "/api/text", b'{"text": "I said yes right away to Daniel."}', pond)
        keyword = events(data)[-1]["session"]["keywords"][0]
        _, data = request(self.base, "POST", "/api/session/focus", json.dumps({"keyword": keyword}).encode(), pond)
        question = events(data)[-1]["text"]

        calls = self.lines()
        self.assertEqual([c["kind"] for c in calls], ["keywords", "question"])
        self.assertEqual(calls[1]["messages"][0]["role"], "system")
        self.assertIn(keyword, calls[1]["messages"][1]["content"])
        self.assertEqual(json.loads(calls[1]["reply"])["question"], question)
        self.assertTrue(calls[1]["session"])

        status, data = request(self.base, "POST", "/api/flag", b'{"note": "not mine"}', pond)
        self.assertEqual(status, 200)
        flag = self.lines()[-1]
        self.assertEqual((flag["type"], flag["call"], flag["note"]), ("flag", calls[1]["id"], "not mine"))
        _, data = request(self.base, "GET", "/api/status")
        self.assertEqual(json.loads(data)["recorded"]["flags"], 1)
        request(self.base, "POST", "/api/session/cancel", b"{}", pond)

    def test_recording_can_be_switched_off(self):
        folder = Path(tempfile.mkdtemp(prefix="bloom-data-"))
        recorder = Recorder(folder / "calls.jsonl", enabled=False)
        recorder.call(kind="turn", device="p", session="", provider="mock", model="m", messages=[], reply="x", ms=1)
        self.assertFalse((folder / "calls.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
