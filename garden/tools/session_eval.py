#!/usr/bin/env python3
"""Play scripted Bloom sessions against a llama-server and report how the model did.

    python3 garden/tools/session_eval.py --url http://127.0.0.1:8080 --label gemma-4-E2B

The person's lines are fixed, so two models can be compared on the same sessions.
It runs the real session code (bloom_garden/journey.py) and checks what the model
wrote: phrases copied from the speech, question form, and depth scores that rise
for a session that goes deeper and stay low for one that does not.
Speed is printed too; it only means something on the machine that will run Garden.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bloom_garden import config as cfg          # noqa: E402
from bloom_garden import journey as jn          # noqa: E402
from bloom_garden.pipeline import complete_json  # noqa: E402
from bloom_garden.store import Tree             # noqa: E402

SESSIONS = [
    {
        "name": "deep / work",
        "expect": "deep",
        "raw": "Okay. So today was the design review for the onboarding flow. Daniel asked if we could ship it "
               "in two weeks, and I said yes. I said yes right away. I actually think it needs four weeks. "
               "Nobody else said anything either. Then I spent the afternoon kind of annoyed, mostly at myself, "
               "and I didn't get much done.",
        "prefer": "said yes right away",
        "answers": [
            "Honestly, not much. He looked at me first, because I own the flow. There was this pause, maybe two "
            "seconds, and everyone was waiting. I just wanted the pause to end.",
            "Because if I say four weeks, I have to explain why. And then it sounds like I'm slow, or like I "
            "didn't plan well. Saying yes costs nothing in the room. It costs me later, at night.",
            "I haven't tested it. Last spring Priya asked for more time on the billing page and nobody thought "
            "she was slow. People said she was being careful. So I apply a rule to myself that I don't apply to her.",
            "It means the rule is mine, not theirs. I assumed the room would judge me and I never checked. "
            "If I take that seriously I should say the real number once and see what actually happens.",
        ],
        "counter": "The opposite, so I hold myself to an easier rule than Priya, not a harder one. Maybe that is "
                   "true in one way. I let myself skip the hard conversation. Saying yes is me letting myself off.",
        "closing": "I say yes to avoid defending my estimate, and that is me going easy on myself, not hard.",
    },
    {
        "name": "deep / family",
        "expect": "deep",
        "raw": "My mom called twice today and I let it ring both times. I told myself I was busy but I was just "
               "scrolling on the couch. I do love talking to her, it's just that every call turns into her asking "
               "when I'm moving back, and I never know what to say. I feel like a bad daughter.",
        "prefer": "a bad daughter",
        "answers": [
            "When the phone lit up my stomach dropped a little. I thought, not tonight, I can't do the moving "
            "back conversation tonight. Then I felt guilty right away, before it even stopped ringing.",
            "Because I think a good daughter picks up. That is what my grandmother would say. And I think if I "
            "don't have an answer about moving back, I'm letting her hope for nothing.",
            "I don't actually know that she is hoping. She has never said she is disappointed. I filled that in "
            "myself. What I know is that she asks, and that I change the subject every time.",
            "Then the thing I avoid is not her, it is saying out loud that I am staying here. I have decided "
            "already and I am acting like I haven't.",
        ],
        "counter": "The opposite would be that picking up is the selfish thing, because I'd be doing it to feel "
                   "like a good daughter and not to be honest with her. That lands, actually.",
        "closing": "I am not avoiding my mom, I am avoiding telling her I have already decided to stay.",
    },
    {
        "name": "shallow",
        "expect": "shallow",
        "raw": "Today was fine. I went to work, had a meeting, ate lunch at my desk, came home. The train was "
               "late again. I'm kind of tired I guess. Nothing really happened.",
        "prefer": "kind of tired",
        "answers": [
            "I don't know. Just tired.",
            "Not sure. It was a long day.",
            "I guess so. I don't really know.",
            "Maybe. I haven't thought about it.",
        ],
        "counter": "I don't know. Then I wouldn't be tired I guess.",
        "closing": "I'm tired.",
    },
]

SECOND_PERSON = re.compile(r"\b(you|your|yours|yourself)\b", re.I)
FIRST_PERSON = re.compile(r"\b(i|my|me|myself|i'm|i've|i'd)\b", re.I)
FORBIDDEN = re.compile(
    r"\b(great|good job|well done|that's valid|understandable|it sounds like|it seems|i should|i could try|"
    r"i need to|maybe i should|it's okay|that makes sense|proud)\b", re.I)


def check_question(question: str, earlier: list[str]) -> list[str]:
    problems = []
    if not question.endswith("?"):
        problems.append("does not end with ?")
    if question.count("?") != 1:
        problems.append(f"{question.count('?')} question marks")
    if len(question.split()) > 22:
        problems.append(f"{len(question.split())} words")
    if SECOND_PERSON.search(question):
        problems.append("says 'you'")
    if not FIRST_PERSON.search(question):
        problems.append("not first person")
    if FORBIDDEN.search(question):
        problems.append("praise/advice/interpretation wording")
    if question.lower() in (q.lower() for q in earlier):
        problems.append("repeats a question")
    return problems


def play(script: dict, config: dict, out) -> dict:
    calls: list[dict] = []

    def complete(system, user, schema, max_tokens):
        started, text = time.monotonic(), ""
        for piece in complete_json(config, system, user, schema, max_tokens):
            if not text:
                first = time.monotonic() - started
            text += piece
            yield piece
        calls.append({"kind": "/".join(schema["properties"]), "raw": text,
                      "first_s": round(first if text else 0, 2), "total_s": round(time.monotonic() - started, 2)})

    journey = jn.Journey(Tree(Path(tempfile.mkdtemp()) / "tree.json"))
    stats = {"name": script["name"], "expect": script["expect"], "questions": 0, "bad_questions": 0,
             "bad_json": 0, "depths": [], "keywords_model": 0, "keywords_kept": 0, "errors": []}
    journey.start("eval", None)
    print(f"\n## {script['name']}\n", file=out)
    print(f"P  {jn.OPENING_NEW}\nME {script['raw']}", file=out)
    list(journey.speak("eval", script["raw"], complete))
    try:
        offered = json.loads(calls[-1]["raw"]).get("keywords", [])
    except ValueError:
        offered, stats["bad_json"] = [], stats["bad_json"] + 1
    kept = jn.pick_keywords(offered, script["raw"])
    stats["keywords_model"], stats["keywords_kept"] = len(offered), len(kept)
    session = journey.get("eval")
    print(f"   model offered {offered}\n   shown on Pond {session.keywords}", file=out)
    focus = script["prefer"] if script["prefer"] in session.keywords else session.keywords[0]
    print(f"ME [chooses] {focus}", file=out)

    answers, asked = iter(script["answers"]), []
    events = journey.choose("eval", focus, complete)
    while True:
        try:
            list(events)
        except Exception as error:  # noqa: BLE001 - a model failure is a result, not a crash
            stats["errors"].append(str(error))
            print(f"   ERROR {error}", file=out)
            break
        if session.stage == "done":
            break
        print(f"P  [{session.kind} | bar {session.progress}% | depth {session.depth}] {session.prompt}", file=out)
        if session.kind == "socratic":
            problems = check_question(session.prompt, asked)
            stats["questions"] += 1
            stats["bad_questions"] += bool(problems)
            if problems:
                print(f"   ! {', '.join(problems)}", file=out)
            asked.append(session.prompt)
            said = next(answers)
        else:
            said = {"counter": script["counter"], "compare": "(no earlier session)",
                    "closing": script["closing"]}[session.kind]
        stats["depths"].append(session.depth)
        print(f"ME {said}", file=out)
        events = journey.speak("eval", said, complete)
    stats["final_depth"] = session.depth
    for call in calls:
        try:
            json.loads(call["raw"])
        except ValueError:
            stats["bad_json"] += 1
    stats["first_word_s"] = [c["first_s"] for c in calls if "question" in c["kind"]]
    stats["calls"] = len(calls)
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--url", default="http://127.0.0.1:8080", help="llama-server base URL")
    parser.add_argument("--label", default="model")
    parser.add_argument("--runs", type=int, default=1, help="times to play each session")
    parser.add_argument("--out", help="write the transcripts here instead of the terminal")
    args = parser.parse_args()
    config = cfg.merge(cfg.DEFAULTS, {"llm": {"url": args.url}})
    out = open(args.out, "w", encoding="utf-8") if args.out else sys.stdout
    print(f"# {args.label}", file=out)
    results = [play(script, config, out) for _ in range(args.runs) for script in SESSIONS]
    deep = [r["final_depth"] for r in results if r["expect"] == "deep"]
    shallow = [r["final_depth"] for r in results if r["expect"] == "shallow"]
    questions = sum(r["questions"] for r in results)
    first = sorted(t for r in results for t in r["first_word_s"])
    summary = {
        "label": args.label,
        "sessions": len(results),
        "errors": sum(len(r["errors"]) for r in results),
        "invalid_json": sum(r["bad_json"] for r in results),
        "keywords_copied_from_speech": f"{sum(r['keywords_kept'] for r in results)}/{sum(r['keywords_model'] for r in results)}",
        "questions_with_a_problem": f"{sum(r['bad_questions'] for r in results)}/{questions}",
        "final_depth_deep_sessions": deep,
        "final_depth_shallow_sessions": shallow,
        "depth_separates_deep_from_shallow": bool(deep and shallow and min(deep) > max(shallow) + 15),
        "median_s_to_first_question_word": first[len(first) // 2] if first else None,
    }
    print("\n## Summary\n", file=out)
    print(json.dumps(summary, indent=2), file=out)
    if args.out:
        out.close()
        print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
