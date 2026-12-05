"""The v2 session: step order, the tree on disk, and the session routes."""

import io
import json
import tempfile
import unittest
from pathlib import Path

from test_garden import events, request, serve  # sets BLOOM_CONFIG before bloom_garden loads

from bloom_garden import config as cfg
from bloom_garden import journey as jn
from bloom_garden import server
from bloom_garden.store import Tree

POND = {"X-Bloom-Device": "pond-test", "Content-Type": "application/json"}
RAW = "Daniel asked if we could ship in two weeks, and I said yes right away. I think it needs four weeks."


class PureTests(unittest.TestCase):
    def test_keywords_must_be_the_persons_own_words(self):
        kept = jn.pick_keywords(
            ["said yes right away", "Fear of conflict", "FOUR WEEKS.", "four weeks", ""], RAW)
        self.assertEqual(kept, ["said yes right away", "FOUR WEEKS"])

    def test_fallback_keywords_come_from_the_speech(self):
        for phrase in jn.fallback_keywords(RAW):
            self.assertIn(phrase, RAW)

    def test_question_is_read_while_the_json_is_still_arriving(self):
        stream, depths, text = jn.QuestionStream(), [], ""
        for piece in ('{"depth_', 'score": 45, "que', 'stion": "Why did I say \\', '"yes\\" so fa', 'st?"}'):
            depth, fresh = stream.feed(piece)
            depths.append(depth)
            text += fresh
        self.assertEqual([d for d in depths if d is not None], [45])
        self.assertEqual(text, 'Why did I say "yes" so fast?')

    def test_question_is_cut_after_its_question_mark(self):
        self.assertEqual(jn.tidy_question(' "Why did I rush?  I wonder. '), "Why did I rush?")

    def test_opening_names_the_branch_and_how_long_ago(self):
        tree = Tree(Path(tempfile.mkdtemp()) / "tree.json")
        branch = tree.add_session(None, "saying yes", {"id": "s1", "date": 1000.0, "closing": "c", "depth": 50})
        journey = jn.Journey(tree)
        self.assertIn("saying yes I talked about yesterday", journey.start("p", branch, now=1000.0 + 90000)["prompt"])
        self.assertIn("last time", journey.start("p", branch, now=1000.0 + 9 * 86400)["prompt"])
        self.assertEqual(journey.start("p", None)["prompt"], jn.OPENING_NEW)

    def test_idle_session_is_dropped_and_nothing_is_saved(self):
        tree = Tree(Path(tempfile.mkdtemp()) / "tree.json")
        journey = jn.Journey(tree)
        journey.start("p", None, now=0.0)
        self.assertIsNone(journey.get("p", now=jn.IDLE_SECONDS + 1.0))
        self.assertEqual(tree.summary(), [])

    def test_low_depth_keeps_asking_until_the_turn_limit(self):
        def shallow(_system, _user, schema, _max):
            reply = {"depth_score": 10}
            if "question" in schema["properties"]:
                reply["question"] = f"What else is there, time {_user.count('A: ')}?"
            if "keywords" in schema["properties"]:
                reply = {"keywords": ["said yes right away", "four weeks", "ship in two weeks"]}
            yield json.dumps(reply)

        journey = jn.Journey(Tree(Path(tempfile.mkdtemp()) / "tree.json"))
        journey.start("p", None)
        list(journey.speak("p", RAW, shallow))
        list(journey.choose("p", "four weeks", shallow))
        kinds = []
        while journey.get("p"):
            kinds.append(journey.get("p").kind)
            list(journey.speak("p", "I do not know.", shallow))
        self.assertEqual(kinds, ["socratic"] * jn.MAX_SOCRATIC + ["counter", "closing"])


class SessionOverHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = cfg.merge(cfg.load(), {"data_dir": tempfile.mkdtemp(prefix="bloom-data-")})
        cls.garden = server.Garden(cls.config, mock=True)

        class Handler(server.Handler):
            garden = cls.garden

            def log_message(self, *args):
                pass

        cls.httpd, cls.base = serve(Handler)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def post(self, path: str, body: dict, headers: dict | None = None):
        status, data = request(self.base, "POST", path, json.dumps(body).encode(), headers or POND)
        return status, data

    def say(self, text: str) -> list[dict]:
        return events(self.post("/api/text", {"text": text})[1])

    def run_session(self, branch: str | None) -> list[str]:
        """Play a whole session; returns every prompt the Pond showed."""
        status, data = self.post("/api/session/start", {"branch": branch})
        self.assertEqual(status, 200)
        prompts = [json.loads(data)["session"]["prompt"]]
        offered = self.say(RAW)
        keywords = next(e for e in offered if e["type"] == "keywords")["items"]
        self.assertEqual(offered[-1]["session"]["stage"], "choose")
        result = events(self.post("/api/session/focus", {"keyword": keywords[0]})[1])
        for _ in range(12):
            done = result[-1]
            self.assertEqual(done["type"], "done", result)
            prompts.append(done["text"])
            if done["session"]["stage"] == "done":
                return prompts
            closing = done["session"]["kind"] == "closing"
            result = self.say("I say yes so the silence ends." if closing else "Because I wanted the pause to end.")
        self.fail("the session did not end")

    def test_a_new_branch_then_a_return_to_it(self):
        first = self.run_session(None)
        self.assertEqual(first[0], jn.OPENING_NEW)
        self.assertIn(jn.COUNTER, first)
        self.assertIn(jn.CLOSING, first)
        self.assertFalse(any("Last time I said" in prompt for prompt in first))
        self.assertEqual(first[-1], "I say yes so the silence ends.")      # their sentence, back once

        tree = json.loads(request(self.base, "GET", "/api/tree")[1])
        self.assertEqual(len(tree["branches"]), 1)
        branch = tree["branches"][0]
        self.assertEqual(branch["sessions"][0]["closing"], "I say yes so the silence ends.")
        self.assertNotIn("turns", branch["sessions"][0])
        self.assertIn(branch["name"], RAW)                                 # named with their own words

        second = self.run_session(branch["id"])
        self.assertIn(branch["name"], second[0])
        compare = jn.COMPARE.format(closing="I say yes so the silence ends.")
        self.assertIn(compare, second)
        self.assertLess(second.index(jn.COUNTER), second.index(compare))
        self.assertLess(second.index(compare), second.index(jn.CLOSING))
        tree = json.loads(request(self.base, "GET", "/api/tree")[1])
        self.assertEqual(len(tree["branches"][0]["sessions"]), 2)
        saved = json.loads((cfg.data_dir(self.config) / "tree.json").read_text())
        self.assertEqual(saved["branches"][0]["sessions"][1]["turns"][0]["answer"], RAW)

    def test_hello_hands_a_garden_started_session_to_the_pond(self):
        headers = {"X-Bloom-Device": "pond-new", "X-Bloom-Version": "0.2.0"}
        status, data = self.post("/api/session/start", {"for_pond": True}, {"Content-Type": "application/json"})
        self.assertEqual((status, json.loads(data)["device"]), (200, ""))
        hello = json.loads(request(self.base, "GET", "/api/hello", headers=headers)[1])
        self.assertEqual(hello["session"]["prompt"], jn.OPENING_NEW)
        self.post("/api/session/cancel", {}, {**headers, "Content-Type": "application/json"})
        hello = json.loads(request(self.base, "GET", "/api/hello", headers=headers)[1])
        self.assertIsNone(hello["session"])

    def test_steps_out_of_order_are_refused_and_free_turns_still_work(self):
        device = {"X-Bloom-Device": "pond-order", "Content-Type": "application/json"}
        status, _ = self.post("/api/session/finish", {}, device)
        self.assertEqual(status, 400)
        result = events(self.post("/api/session/focus", {"keyword": "x"}, device)[1])
        self.assertEqual(result[-1]["type"], "error")
        free = events(self.post("/api/text", {"text": "hello"}, device)[1])
        self.assertEqual(free[-1]["type"], "done")
        self.assertNotIn("session", free[-1])

    def test_branch_delete_is_for_the_garden_itself(self):
        status, data = self.post("/api/control/delete-branch", {"id": "nope"})
        self.assertEqual((status, json.loads(data)["ok"]), (200, False))


if __name__ == "__main__":
    unittest.main()


class CompactGrammarTests(unittest.TestCase):
    """The local model is held to JSON without whitespace (pipeline.compact_grammar)."""

    def test_each_schema_becomes_one_line_of_json(self):
        from bloom_garden import journey, pipeline
        question = pipeline.compact_grammar(journey.QUESTION_SCHEMA)
        self.assertIn('"\\"depth_score\\":" ("100" | [1-9] [0-9] | [0-9]) "," "\\"question\\":" str', question)
        self.assertIn('"[" str ("," str){2,3} "]"', pipeline.compact_grammar(journey.KEYWORDS_SCHEMA))
        self.assertNotIn("question", pipeline.compact_grammar(journey.DEPTH_SCHEMA))

    def test_the_local_model_gets_the_grammar_and_a_hosted_one_the_schema(self):
        from bloom_garden import config as cfg, journey, pipeline
        config = cfg.merge(cfg.DEFAULTS, {})
        sent = []
        original = pipeline.urlopen
        pipeline.urlopen = lambda request, timeout=0: sent.append(json.loads(request.data)) or io.BytesIO(b"data: [DONE]\n")
        try:
            list(pipeline.complete_json(config, "s", "u", journey.DEPTH_SCHEMA, 40))
            config["llm"]["provider"], config["gemini"]["api_key"] = "gemini", "k"
            list(pipeline.complete_json(config, "s", "u", journey.DEPTH_SCHEMA, 40))
        finally:
            pipeline.urlopen = original
        self.assertIn("grammar", sent[0])
        self.assertNotIn("response_format", sent[0])
        self.assertEqual(sent[1]["response_format"]["type"], "json_schema")
        self.assertNotIn("grammar", sent[1])
