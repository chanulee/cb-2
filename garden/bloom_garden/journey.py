"""The Bloom v2 session, step by step (interaction-v2/README.md).

    opening   Pond shows the first question            person speaks raw material
    choose    Garden offers phrases from that speech    person picks one: the Focus
    socratic  one generated question per turn          person answers; depth is scored
    counter   the fixed opposite question, once        person answers
    compare   last closing sentence, verbatim          person answers (existing branch only)
    closing   the fixed one-sentence question          person says it; it is stored verbatim
    done      the branch has grown

Garden owns the order of the steps. The language model writes only the Socratic
questions, picks the phrases to offer, and scores depth; every other line the Pond
shows is fixed text or the person's own words.
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from typing import Callable, Iterator

from .pipeline import display_text
from .store import Tree

OPENING_NEW = "How was my day today?"
OPENING_AGAIN = "That {name} I talked about {when}, how is it {now}?"
COUNTER = "What if the exact opposite of what I just said were true?"
COMPARE = "Last time I said this: '{closing}' How does today's thinking connect with it?"
REPEAT_FALLBACK = "What am I leaving out when I say that?"
CLOSING = "If I put it in one sentence, what am I thinking right now?"

MIN_SOCRATIC = 2          # answers before the counter-question may come
MAX_SOCRATIC = 4          # answers after which it comes regardless of depth
DEPTH_TO_MOVE_ON = 60     # depth that ends the Socratic loop once MIN_SOCRATIC is met
OPEN_PROGRESS_CAP = 80    # the bar cannot pass this before the fixed steps are done
IDLE_SECONDS = 20 * 60    # an untouched session is dropped, unsaved
ANSWER_WORDS = 130        # words of each answer kept in the prompt

KEYWORDS_SYSTEM = """You pick phrases out of what a person just said aloud in a moment of self-reflection.

Return 3 or 4 short phrases, each 2 to 5 words, copied word for word from their speech. Pick the phrases that carry a feeling, a judgment about themselves, a tension or something left unexplained. Skip plain facts such as times, names and places. Do not reword, summarize or add anything."""

KEYWORDS_SCHEMA = {
    "type": "object",
    "properties": {"keywords": {"type": "array", "minItems": 3, "maxItems": 4, "items": {"type": "string"}}},
    "required": ["keywords"],
}

QUESTION_SYSTEM = """You are the inner voice of a person in a short ritual of self-reflection. You read what they have said so far and do two things.

1. depth_score: an integer from 0 to 100 for how specific and self-examining their answers are so far, taken together.
   0-20: only events, what happened.
   21-40: feelings are named.
   41-60: reasons for those feelings or actions are given.
   61-80: an assumption or their own part in it is examined.
   81-100: a view has been tested or has changed, and they say exactly how.
   A short or vague last answer must not raise the score.

2. question: exactly one question, written in the first person as their own thought ("I", "my", never "you"), at most 22 words, in plain words. It stays on the Focus and quotes or points at a specific phrase from their last answer. The step instruction given with the conversation says what this question is for; do not reuse its wording.

Never praise, agree, reassure, advise, summarize or interpret. Never state what they feel. Do not repeat an earlier question. Only ask."""

QUESTION_SCHEMA = {
    "type": "object",
    "properties": {
        "depth_score": {"type": "integer", "minimum": 0, "maximum": 100},
        "question": {"type": "string"},
    },
    "required": ["depth_score", "question"],
}

DEPTH_SYSTEM = QUESTION_SYSTEM.split("\n\n2. question")[0].replace("do two things", "do one thing")
DEPTH_SCHEMA = {
    "type": "object",
    "properties": {"depth_score": {"type": "integer", "minimum": 0, "maximum": 100}},
    "required": ["depth_score"],
}

# What each Socratic turn is for. They describe the aim; the model must find the words
# in the person's last answer, not in these lines.
STEPS = (
    "Make it concrete. Ask about the one moment the Focus points at: what I noticed, thought or felt right then.",
    "Go under it. Ask for the reason, fear or belief that made my last answer true for me.",
    "Test it. Ask whether that reason or belief is actually so, and what I have seen that shows it.",
    "Follow it. Ask what it would mean for me if my last answer is right.",
)

# complete(system, user, schema, max_tokens) -> pieces of the JSON text as they arrive
Complete = Callable[[str, str, dict, int], Iterator[str]]

_WORD = re.compile(r"[a-z0-9']+")


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower().replace("’", "'"))


def _clip(text: str, words: int = ANSWER_WORDS) -> str:
    parts = text.split()
    return text if len(parts) <= words else " ".join(parts[:words]) + " ..."


def pick_keywords(candidates: list, speech: str, limit: int = 4) -> list[str]:
    """Keep the phrases that really occur in the speech; they must be the person's own words."""
    spoken = " " + " ".join(_words(speech)) + " "
    kept: list[str] = []
    for candidate in candidates:
        phrase = " ".join(str(candidate).split()).strip(" .,;:!?\"'")
        normal = " ".join(_words(phrase))
        if not normal or f" {normal} " not in spoken or not 1 <= len(normal.split()) <= 7:
            continue
        if any(normal == " ".join(_words(k)) for k in kept):
            continue
        kept.append(phrase)
    return kept[:limit]


def fallback_keywords(speech: str, limit: int = 3) -> list[str]:
    """Without a usable model answer: the opening words of the longest clauses."""
    clauses = [c.strip() for c in re.split(r"[.,;!?]+", speech) if len(c.split()) >= 3]
    clauses.sort(key=lambda c: len(c.split()), reverse=True)
    return [" ".join(c.split()[:5]) for c in clauses[:limit]] or [" ".join(speech.split()[:5])]


class QuestionStream:
    """Reads `{"depth_score": n, "question": "..."}` while it is still being written."""

    _DEPTH = re.compile(r'"depth_score"\s*:\s*(-?\d+)\s*[,}]')
    _START = re.compile(r'"question"\s*:\s*"')

    def __init__(self) -> None:
        self.raw = ""
        self.depth: int | None = None
        self.sent = 0

    def feed(self, piece: str) -> tuple[int | None, str]:
        """(depth when it first becomes known, new characters of the question)."""
        self.raw += piece
        depth = None
        if self.depth is None:
            match = self._DEPTH.search(self.raw)
            if match:
                self.depth = depth = max(0, min(100, int(match.group(1))))
        text = self.question()
        fresh, self.sent = text[self.sent:], max(self.sent, len(text))
        return depth, fresh

    def question(self) -> str:
        match = self._START.search(self.raw)
        if not match:
            return ""
        body, escaped, end = self.raw[match.end():], False, None
        for index, char in enumerate(body):
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                end = index
                break
        if end is None:
            body = re.sub(r"\\(u[0-9a-fA-F]{0,3})?$", "", body)   # an escape cut in half
        else:
            body = body[:end]
        try:
            return str(json.loads(f'"{body}"'))
        except ValueError:
            return ""


def tidy_question(text: str) -> str:
    """One line that ends as a question."""
    text = " ".join(text.split()).strip(" \"'")
    if "?" in text:
        text = text[: text.rindex("?") + 1]
    return text


class Session:
    def __init__(self, branch: dict | None, last: dict | None, now: float) -> None:
        self.id = uuid.uuid4().hex[:8]
        self.branch_id = branch["id"] if branch else None
        self.branch_name = branch["name"] if branch else ""
        self.previous_closing = (last or {}).get("closing", "")
        self.kind = "opening"         # what the current prompt is
        self.stage = "speak"          # speak | choose | done
        self.prompt = OPENING_NEW
        if branch:
            days = int((now - (last or {}).get("date", now)) // 86400)
            when = "earlier today" if days < 1 else "yesterday" if days < 2 else "last time"
            self.prompt = OPENING_AGAIN.format(name=branch["name"], when=when, now="now" if days < 1 else "today")
        self.focus = ""
        self.keywords: list[str] = []
        self.turns: list[dict] = []   # {"kind", "question", "answer"}
        self.depth = 0
        self.progress = 0
        self.closing = ""
        self.started = self.touched = now

    def socratic_answers(self) -> int:
        return sum(1 for turn in self.turns if turn["kind"] == "socratic")

    def view(self) -> dict:
        """What a Pond is told. Its font draws ASCII only, so the text is reduced to that."""
        return {
            "id": self.id, "stage": self.stage, "kind": self.kind, "prompt": display_text(self.prompt),
            "progress": self.progress, "keywords": [display_text(k) for k in self.keywords],
            "focus": display_text(self.focus), "branch": self.branch_id,
            "branch_name": display_text(self.branch_name),
        }

    def conversation(self) -> str:
        lines = [f'Focus: "{self.focus}"', "", "Conversation so far:"]
        for turn in self.turns:
            lines += [f"Q: {turn['question']}", f"A: {_clip(turn['answer'])}"]
        return "\n".join(lines)


class Journey:
    """All sessions in progress, keyed by Pond."""

    def __init__(self, tree: Tree) -> None:
        self.tree = tree
        self.sessions: dict[str, Session] = {}
        self.lock = threading.Lock()

    # ---- lifecycle -------------------------------------------------------------
    def start(self, device: str, branch_id: str | None, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        branch = self.tree.branch(branch_id) if branch_id else None
        if branch_id and branch is None:
            raise ValueError("that branch does not exist")
        session = Session(branch, self.tree.last_session(branch_id) if branch else None, now)
        with self.lock:
            self.sessions[device] = session
        return session.view()

    def get(self, device: str, now: float | None = None) -> Session | None:
        now = time.time() if now is None else now
        with self.lock:
            session = self.sessions.get(device)
            if session and now - session.touched > IDLE_SECONDS:
                del self.sessions[device]
                return None
            return session

    def view(self, device: str) -> dict | None:
        session = self.get(device)
        return session.view() if session else None

    def cancel(self, device: str) -> None:
        with self.lock:
            self.sessions.pop(device, None)

    def claim(self, device: str) -> None:
        """A session started on the Garden screen belongs to the first Pond that checks in."""
        with self.lock:
            if device not in self.sessions and "" in self.sessions:
                self.sessions[device] = self.sessions.pop("")

    def overview(self) -> list[dict]:
        with self.lock:
            return [{"device": device, **session.view()} for device, session in self.sessions.items()]

    def finish(self, device: str) -> dict:
        """The person chose to end: go straight to the closing question."""
        session = self._require(device, "speak")
        if not session.focus:
            raise ValueError("the session has no Focus yet")
        session.kind, session.prompt = "closing", CLOSING
        session.touched = time.time()
        return session.view()

    def _require(self, device: str, stage: str) -> Session:
        session = self.get(device)
        if session is None:
            raise ValueError("no session is open on this Pond")
        if session.stage != stage:
            raise ValueError(f"the session is waiting for '{session.stage}', not '{stage}'")
        return session

    # ---- steps -----------------------------------------------------------------
    def choose(self, device: str, keyword: str, complete: Complete) -> Iterator[dict]:
        """Step 5 then the first question of step 6."""
        session = self._require(device, "choose")
        keyword = " ".join(keyword.split())[:80]
        if not keyword:
            raise ValueError("no keyword was chosen")
        session.focus, session.stage, session.touched = keyword, "speak", time.time()
        if not session.branch_name:
            session.branch_name = keyword
        yield from self._ask(session, complete)

    def speak(self, device: str, speech: str, complete: Complete) -> Iterator[dict]:
        """The person finished speaking. Yields keywords, progress and delta events."""
        session = self._require(device, "speak")
        session.touched = time.time()
        if session.kind == "closing":
            yield from self._close(session, speech, device)
            return
        session.turns.append({"kind": session.kind, "question": session.prompt, "answer": speech})
        if session.kind == "opening":
            session.keywords = self._keywords(speech, complete)
            session.stage, session.prompt = "choose", ""
            yield {"type": "keywords", "items": session.keywords}
            return
        yield from self._ask(session, complete)

    def _keywords(self, speech: str, complete: Complete) -> list[str]:
        try:
            raw = "".join(complete(KEYWORDS_SYSTEM, f"What I said:\n{_clip(speech, 220)}", KEYWORDS_SCHEMA, 120))
            found = pick_keywords(json.loads(raw).get("keywords", []), speech)
        except (ValueError, AttributeError, OSError):
            found = []
        return found if len(found) >= 2 else fallback_keywords(speech)

    def _next_kind(self, session: Session) -> str:
        kinds = [turn["kind"] for turn in session.turns]
        answers = session.socratic_answers()
        if "counter" not in kinds:
            enough = answers >= MIN_SOCRATIC and session.depth >= DEPTH_TO_MOVE_ON
            return "counter" if enough or answers >= MAX_SOCRATIC else "socratic"
        if session.previous_closing and "compare" not in kinds:
            return "compare"
        return "closing"

    def _ask(self, session: Session, complete: Complete) -> Iterator[dict]:
        """Score what was said, then put the next prompt on the Pond."""
        kinds = [turn["kind"] for turn in session.turns]
        if "counter" not in kinds and session.socratic_answers() < MAX_SOCRATIC:
            # One call scores and asks. The score comes first; if it says the Socratic
            # loop is over, the rest of the answer is not read.
            step = STEPS[min(session.socratic_answers(), len(STEPS) - 1)]
            user = f"{session.conversation()}\n\nStep instruction: {step}"
            stream = QuestionStream()
            pieces = complete(QUESTION_SYSTEM, user, QUESTION_SCHEMA, 110)
            try:
                for piece in pieces:
                    depth, _ = stream.feed(piece)
                    if depth is not None:
                        self._score(session, depth)
                        if self._next_kind(session) != "socratic":
                            break
                        yield {"type": "progress", "depth": session.progress}
            finally:
                getattr(pieces, "close", lambda: None)()
            if self._next_kind(session) == "socratic":
                question = tidy_question(stream.question())
                if not question:
                    raise RuntimeError("the model wrote no question")
                asked = {turn["question"].lower() for turn in session.turns}
                if question.lower() in asked:       # a small model stuck on a short answer
                    question = REPEAT_FALLBACK
                # Sent whole: the Pond breathes first and shows the question after.
                session.kind, session.prompt = "socratic", question
                yield {"type": "delta", "text": question}
                return
        else:
            try:
                raw = "".join(complete(DEPTH_SYSTEM, session.conversation(), DEPTH_SCHEMA, 40))
                self._score(session, int(json.loads(raw)["depth_score"]))
            except (ValueError, KeyError, TypeError, OSError):
                pass    # keep the last score; the fixed steps do not depend on it
        kind = self._next_kind(session)
        session.kind = kind
        session.prompt = {
            "counter": COUNTER, "closing": CLOSING,
            "compare": COMPARE.format(closing=session.previous_closing),
        }[kind]
        if kind == "closing":
            session.progress = 100
        elif kind == "compare":
            session.progress = max(session.progress, 90)
        yield {"type": "progress", "depth": session.progress}
        yield {"type": "delta", "text": session.prompt}

    @staticmethod
    def _score(session: Session, depth: int) -> None:
        session.depth = max(session.depth, max(0, min(100, depth)))
        session.progress = max(session.progress, min(session.depth, OPEN_PROGRESS_CAP))

    def _close(self, session: Session, speech: str, device: str) -> Iterator[dict]:
        session.closing = speech
        session.stage, session.kind, session.prompt, session.progress = "done", "done", "", 100
        session.branch_id = self.tree.add_session(session.branch_id, session.branch_name, {
            "id": session.id, "date": time.time(), "focus": session.focus,
            "closing": speech, "depth": session.depth, "turns": session.turns,
        })
        with self.lock:
            if self.sessions.get(device) is session:
                del self.sessions[device]
        yield {"type": "progress", "depth": 100}
        yield {"type": "delta", "text": speech}     # their own sentence, back once


def mock_complete(_system: str, user: str, schema: dict, _max_tokens: int) -> Iterator[str]:
    """Stands in for the model in --mock mode and in tests."""
    properties = schema["properties"]
    if "keywords" in properties:
        speech = user.split("\n", 1)[1]
        yield json.dumps({"keywords": fallback_keywords(speech, 3)})
        return
    turns = user.count("\nA: ")
    reply: dict = {"depth_score": min(100, 20 * turns)}
    if "question" in properties:
        reply["question"] = f"What is underneath what I just said, the {turns} time I look at it?"
    text = json.dumps(reply)
    for index in range(0, len(text), 7):
        yield text[index:index + 7]
