**English** | [한국어](README.ko.md)

# Garden

The Jetson side of Bloom 2, an app on [Jetson Server](https://github.com/chanulee/jetson-server).
It needs only the Python that ships with Ubuntu. Speech to text (`whisper-server`) is a
child process of Garden; the language model is Jetson Server's `llama-server`, which
Garden borrows while it runs ([`bloom_garden/jetson.py`](bloom_garden/jetson.py)).

## Everyday use

| Do this | To |
| --- | --- |
| `bloom on` (or double-click **Bloom Garden** on the desktop) | start Garden and speech to text, load the LLM through Jetson Server |
| `bloom off` (or right-click the icon, "Turn Bloom off") | stop them and give the LLM back, freeing the memory |
| `bloom boot on` | start Bloom whenever the Jetson starts, also headless |
| `python3 -m bloom_garden --mock` | run with canned answers and no model, to test a Pond |

The dashboard at <http://localhost:8775> shows whether the models are loaded, which
Ponds have checked in, the firmware Garden offers, and the recent turns with their
timings. Its text box runs a turn without a Pond and previews the wordstream.

Two more pages:

- <http://localhost:8775/tree.html> is the tree. Touch a branch to continue it, or
  **+ new branch**. Put this page full screen on the Garden's display.
- <http://localhost:8775/> is the dashboard, in three columns:
  - **Garden**: status, Ponds (with adding one and firmware), and Bloom on this Jetson.
  - **Try it**: the Pond in the browser and the recent turns. It walks through a whole
    session as a person goes through it: a Garden screen with the tree beside the
    round Pond screen, and below them the step you are on (1 to 10), what happens in
    it and the buttons for it (Pick up the Pond, Press to speak, Done, Hold to end,
    Put the Pond back). You type what you would say. With no branch chosen it sends a
    free turn, as the firmware does today. It starts sessions in its own name and
    never says hello, so it never takes a session meant for a real Pond.
  - **Lab**: the wordstream (the **Pond** preset is what the firmware does; the others
    are experiments), the settings in use, and the logs.

## Settings

`~/.config/bloom/garden.json` is created on first start. Only the keys you want to
change need to be in it; the defaults are in [`bloom_garden/config.py`](bloom_garden/config.py).

```json
{
  "wpm": 300,
  "language": "en",
  "breath_seconds": 8,
  "llm": { "model": "gemma-4-E2B-it-Q4_K_M.gguf" },
  "firmware": { "auto_install": false }
}
```

To change what the model is told, copy [`bloom_garden/system_prompt.txt`](bloom_garden/system_prompt.txt)
to `~/.config/bloom/system_prompt.txt` and edit the copy. Run `bloom restart` after changes.

`llm.model` names a file in Jetson Server's model folder (`llm models` lists them); empty
means the first of Qwen3.5-4B and Gemma 4 E2B that is there. Context size is Jetson
Server's (`llm ctx`). `llm.provider` is `jetson-server` (default), `gemini`, or `local`
for an OpenAI-compatible server at `llm.url` that something else runs (`mac/bloom local`).

Garden looks for `whisper.cpp/build/bin/whisper-server` and its model under
`~/.local/share/bloom`, then `$BLOOM_SCRATCH_DIR`, then `~/.gemini/antigravity/scratch`
(the earlier `archive/garden/g4q4-setup` location). If a server already answers on port
8091, Garden uses it and starts nothing.

## Development

```bash
cd garden
python3 -m unittest discover -s tests -v    # no model, GPU or network needed
python3 -m bloom_garden --mock --open
```

- `bloom_garden/journey.py` the session: step order, prompts, depth ([`../interaction-v2/README.md`](../interaction-v2/README.md))
- `bloom_garden/store.py` the tree on disk (`~/.local/share/bloom/tree.json`)
- `bloom_garden/pipeline.py` one turn: PCM → whisper.cpp → llama.cpp → events
- `bloom_garden/server.py` HTTP routes ([`../PROTOCOL.md`](../PROTOCOL.md))
- `bloom_garden/services.py` whisper-server, the mDNS advert, and asking for the LLM
- `bloom_garden/jetson.py` borrowing Jetson Server's LLM on start and giving it back on stop
- `bin/bloom` the Jetson's `bloom` command: the systemd unit, on/off, boot, updates
- `bloom_garden/firmware.py` the Pond image Garden serves
- `bloom_garden/static/` dashboard with the Pond in the browser and the wordstream lab (`index.html`), tree (`tree.html`)
- `tools/session_eval.py` plays scripted sessions against a model and checks what it wrote

## Choosing the language model

`tools/session_eval.py` plays three fixed sessions (two that go deeper, one where the
person keeps answering "I don't know") through the real session code and checks the
model's part. Results on 2026-12-04, Q4_K_M files, llama.cpp on a CPU, two runs each:

| Model | File | Questions with a problem | Depth, deeper sessions | Depth, shallow session | What the questions were like |
| --- | --- | --- | --- | --- | --- |
| Qwen3.5-4B | 2.7 GB | 1 of 17 (one over 22 words) | 82, 82, 85, 86 | 42, 42 | pick up a specific phrase: "What specific fear or belief made me choose to end the pause immediately?" |
| Gemma 4 E4B | 5.0 GB | 0 of 16 | 75, 85, 75, 85 | 45, 35 | close to Qwen; too large to share 8 GB with speech recognition |
| Gemma 4 E2B | 3.1 GB | 4 of 16 (a repeat, third person) | 65, 65, 61, 65 | 20, 25 | correct but plain: "What made me want that pause to end?" |
| LFM3-1.7B | 1.1 GB | 6 of 6 (all say "you") | 61, 68 | 61 | gave every session the same depth |

All four always returned valid JSON once the schema was enforced. Gemma 4 needs a
thinking budget of zero (`pipeline.NO_THINKING`); without it E2B thinks until the
token limit and answers with nothing.

The installer therefore downloads Qwen3.5-4B. What this table cannot say is speed on
the Jetson: reports put Qwen3.5-4B near 10 tokens per second and Gemma 4 E2B near 21
on the Orin Nano. A question is about 45 tokens, so both should fit inside the
8-second breathing pause, but measure it:

```bash
python3 garden/tools/session_eval.py --url http://127.0.0.1:8080 --label qwen-on-jetson
```

`BLOOM_LLM=gemma ./garden/install.sh --skip-flash` installs Gemma 4 E2B instead. When
both files are present Garden uses Qwen; delete the one you do not want from
`~/.local/share/bloom/models/`, or name one in `garden.json`.
