# Interaction v2: BLOOM user journey

Status: the Garden side is implemented (`garden/bloom_garden/journey.py`, `store.py`,
`static/tree.html`) and can be tried end to end with the Pond in the browser
on the dashboard (`static/index.html`), which follows the steps below one by one. The Pond firmware does not speak it yet. The choices made while
implementing are listed at the end, under "Decisions taken in the implementation".

- Paper: Singh, Taneja, Guan, Ghosh. *Protecting Human Cognition in the Age of AI*. Tools for Thought at CHI '25. arXiv:2502.12447v3.
- Product concept: <https://mapprojectoffice.com/work/cognitive-bloom/>
- User journey map (FigJam): <https://www.figma.com/board/qF1ZWOxy3qd5NY6LT0sHfc>

The design drops the four fixed areas (tilt selection) and clicking on flowing
words, and moves to a **text (ASCII) tree on the Garden touchscreen** and a
**loop of deep breathing and Socratic questioning**. It resolves the hardware
and UX bottlenecks of v1.

## Three core UX bottlenecks the v2 pivot resolves

- **Removes motor-cognitive overload.** Removes the fatigue of the earlier
  approach, where the person had to time a bezel press on a question passing
  quickly as a speed-reading wordstream. Instead the roles are separated: the
  person first picks a **keyword or nuance extracted from their own speech**,
  then reads the Socratic question the Pond asks with full attention.
- **Turns system latency into ritual.** The roughly 10 seconds of silence taken
  by speech-to-text and LLM inference becomes **deep breathing in time with the
  expansion and contraction of the particles**, not a boring loading state. It
  is a physical and cognitive buffer in which the person steps back from the raw
  material they just poured out and looks at it objectively.
- **From fixed categories to organic context (branches).** Instead of fitting
  thoughts into four predefined categories, the person chooses on a single text
  tree whether to **continue yesterday's thought (an existing branch) or sprout
  a new one (a new branch)**. This builds a long-term trajectory of thinking.

## Updated user journey map (BLOOM v2)

| Phase | Step | User action | System response (Garden & Pond) | Design intent and technical point |
| --- | --- | --- | --- | --- |
| **BEFORE** | **1. Explore the tree and choose a branch** | Looks at the **text (ASCII) tree** shown on the Garden's touchscreen, then touches the branch they were continuing yesterday, or touches **Create new branch** | Plays a text-growing animation from the selected branch. At the same time the docked **Pond glows**, inviting the person to pick it up | A self-initiated start with no notification (Dewey prerequisite 1). Continuity of thought (existing branch) and a fresh start (new branch) are separated spatially |
| **BEGIN** | **2. Pick up the Pond and get a tailored opening** | Picks up the glowing Pond | The Pond screen activates and shows a casual first question matched to the selected branch.<br>• **New branch:** fixed script (*"How was my day today?"*)<br>• **Existing branch:** question based on the earlier context (*"That [topic] I talked about yesterday, how was it today?"*) | Minimizes early AI involvement, but connects the previous session's context naturally only when the branch is an existing one |
| | **3. Speak raw thoughts (raw material)** | Talks freely about what happened today and what they think, as if talking to a friend (the turn ends with a bezel click or silence detection) | While recording, only the particles react. It listens without showing text and without interrupting | Before any judgment or summary, the person fully produces the first raw material themselves |
| **REFLECT**<br>*(repeats for 2-3 turns)* | **4. Breathing and background analysis** | Holding the Pond, takes short deep breaths in time with the particle movement and turns over what they just said | **Pond:** particles expand and contract as if breathing in and out (about 8-10 seconds)<br>**Garden:** transcribes the speech, then extracts the key keywords and nuances from what the person said | Turns technical processing time into cognitive room. Prevents the break in thinking that an immediate answer causes |
| | **5. Choose a keyword or nuance** | From the few keywords and nuances shown on screen, touches/selects the one they most want to dig into right now | Fixes the selected keyword as this session's **Focus** and syncs it to the Garden | The AI does not set the topic. The person points directly at the key gap in their own words |
| | **6. Socratic question and depth measurement** | Reads the question flowing as a wordstream and keeps answering in depth for 2-3 turns, centered on the selected keyword | Gemma receives the whole conversation plus the Focus and generates a Socratic question and a thinking-depth score (`depth %`) at the same time. The progress bar rises by the **depth ratio**, not by time | Dewey 3 (persistent consideration) + Bloom (analyze, evaluate). The backend controls progress with JSON (`{question, depth_percent}`) |
| | **7. Counter-question on the opposite possibility (once)** | In response to *"What if the exact opposite of what I just said were true?"*, assumes the opposite case out loud | Once per session, throws a counterfactual question that shakes the existing belief. Praise, agreement, advice and summary are excluded entirely | Dewey 4 (suspended judgment) and blocking the LLM's sycophancy bias |
| | **8. Compare a past sentence with today** *(existing branch only)* | Sees the original closing sentence they left in the last session, and says how today's thinking continues from it or has changed | *"Last time I said this: '(previous closing sentence, verbatim)'. How does today's thinking connect with it?"* (shown verbatim, not as an AI summary) | Dewey 2 and 5 (connecting past experience with the present). The retrospective effect is strongest on an existing branch that continues from yesterday |
| **END** | **9. Self-directed one-sentence summary** | When the progress bar reaches 100%, long-presses the bezel to choose to end, and says the thought they arrived at today in **one sentence of their own** | Shows *"If I put it in one sentence, what am I thinking right now?"*, then reflects the person's sentence back once as a wordstream and stores it verbatim | The person performs Bloom's top level (Create) directly. Prevents the "illusion of understanding" that arises when AI summarizes for them |
| | **10. Dock the Pond and the text tree grows** | Puts the Pond back down on the Garden | On the Garden's **text (ASCII) tree**, that branch actually grows by the depth of thinking reached (no score or evaluation text) | Feedback in which the person's reflective effort itself, not an AI evaluation, accumulates as a living text landscape |

## Details to settle together for the `cb-2` implementation

Fixing these three before designing the Gemma prompt and the front end (Garden
touchscreen, Pond round screen) will make development much smoother.

1. **Gemma's structured response schema (depth-based progress).** If the LLM
   returns not only the question text each turn but
   `{"depth_score": 45, "question": "..."}`, with the logical specificity and
   self-reflection depth of the conversation so far as a number from 0 to 100,
   the structure of "handing over a progress number together with the generated
   question" can be implemented exactly.
2. **Conditional execution of step 8 (past sentence comparison).** On the first
   day of a new branch (Day 1) there is no previous sentence to load, so step 8
   is skipped automatically and the flow goes to step 9 (today's one-sentence
   summary). Step 8 activates only when the person touches an existing branch to
   continue it, so the flow does not break.
3. **Data mapping of the text (ASCII) tree.** Decide whether the text fragments
   that make up the tree on the Garden screen are decorative symbols, or whether
   the **verbatim one-sentence closings (step 9) and keywords from each session
   accumulate as the actual text that forms the branches and leaves**. The
   second makes a much more narrative interface.

## Decisions taken in the implementation

Each of these was open in the text above. They are choices, written down so they can
be changed in one place (`garden/bloom_garden/journey.py` unless noted).

**What a branch is.** A branch is one concern the person keeps coming back to. It is
not a date, not a fixed category (work, life) and not a skill (critical thinking,
self-understanding).

- Its name is the Focus the person picked in the branch's first session: a phrase
  from their own speech. Nobody types a name and the model does not invent one.
- Time runs along the branch. Each finished session adds one twig, in order, with its
  date. The tree therefore shows both: topics side by side, time within each.
- Fixed categories were rejected because step 2 ("That [topic] I talked about
  yesterday") and step 8 (last closing sentence, verbatim) only make sense when a
  branch is one specific thread. "Work" is too wide to continue from.
- Grouping by skill was rejected because the model would have to label the person's
  thinking, which the design forbids everywhere else.
- Branches are listed most recently used first. A branch exists only once a session
  on it has been finished; an abandoned session leaves nothing.

**Tree text (item 3).** The second option: each twig is the closing sentence exactly
as transcribed. The twig's stem is longer the deeper the session went
(2 + depth / 8 characters). No number is shown.

**Schema (item 1).** `{"depth_score": 0-100, "question": "..."}`, enforced by
llama-server's JSON-schema grammar. `depth_score` comes first so Garden knows the
score before the question is written.

**Step order.**
1. Opening. New branch: "How was my day today?". Existing branch: "That {name} I
   talked about {earlier today | yesterday | last time}, how is it {now | today}?".
   Fixed text; the model is not involved.
2. Raw speech, then three or four phrases copied from it. A phrase the model did not
   copy word for word is dropped. The person picks one, once per session.
3. Socratic turns: at least 2, at most 4. The loop ends after 2 when depth has
   reached 60, and after 4 regardless. Each turn has an aim (make it concrete, go
   under it, test it, follow it).
4. The opposite question, once, fixed text.
5. The last closing sentence, only on an existing branch, after the opposite question.
6. The closing question. Garden moves there by itself when steps 4 and 5 are done;
   `POST /api/session/finish` (the long press) moves there earlier.

**Depth and the bar.** Session depth is the highest score so far; it never goes down.
The bar shows depth, but stops at 80 until the fixed steps are done, and is 100 at
the closing question. A session that stays shallow still ends (after 4 turns); its
twig is short.

**Breathing.** The Pond breathes for at least 8 seconds (`breath_seconds`) after the
person speaks, and longer if Garden needs longer. There is no breathing after the
keyword choice.

**Without the hardware that is not specified yet.** Touchscreen: the tree is a web
page, shown full screen in a browser on the Jetson. Dock and pick-up: a session
starts when a branch is touched and the Pond says hello; the tree grows when the
closing sentence is stored, not when the Pond is put down. Bezel: the Pond's screen
button or BOOT button ends a turn. Silence detection is not implemented.

**Stored on the Jetson.** `~/.local/share/bloom/tree.json` holds every finished
session with its full transcript. `POST /api/control/delete-branch` removes a branch.
There is no way yet to correct a closing sentence that was transcribed wrongly.
