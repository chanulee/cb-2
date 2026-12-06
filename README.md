**English** | [한국어](README.ko.md)

# Bloom 2

Bloom 2 is the working follow-up to [Cognitive Bloom](https://mapprojectoffice.com/work/cognitive-bloom/),
a device for a short ritual of self-reflection. You press a button on a small round
handheld and say what is on your mind. A computer in your home turns that into a
first-person thought with one question, and the handheld shows it one word at a time.
Nothing leaves your home network.

| | Pond | Garden |
| --- | --- | --- |
| Hardware | Waveshare ESP32-S3 Touch AMOLED 1.75 | NVIDIA Jetson Orin Nano Super Developer Kit |
| Job | Button, microphones, wordstream display | Speech to text, questions, firmware updates; the language model runs on [Jetson Server](https://github.com/chanulee/jetson-server) |
| Code | [`pond/`](pond/) (ESP-IDF, C++) | [`garden/`](garden/) (Python standard library) |

## Install

**First time: follow the [setup manual (SETUP.ko.md, Korean)](SETUP.ko.md).** One line on the Jetson, one on a Mac.

| Where | Paste |
| --- | --- |
| Jetson terminal (once) | `sudo apt update && sudo apt install -y openssh-server && hostname -I && whoami` |
| Mac terminal | `curl -fsSL https://raw.githubusercontent.com/chanulee/cb-2/main/mac/install.sh \| bash` |

What follows installs from the Jetson itself, without a Mac.

You need both devices, a USB-C data cable, and a Wi-Fi network with a 2.4 GHz band.
The Jetson runs its normal Ubuntu desktop (JetPack) and is online.

**1. On the Jetson, open a terminal and paste one line:**

```bash
curl -fsSL https://raw.githubusercontent.com/chanulee/cb-2/main/install.sh | bash
```

It works through eight steps: system packages; [Jetson Server](https://github.com/chanulee/jetson-server)
with the Qwen3.5-4B model (2.7 GB), if it is not installed yet; CUDA and swap; whisper.cpp
with its `base.en` model; the `bloom` command and its service; the desktop icon (only
with a desktop); the Pond firmware; and turning Bloom on. Jetson Server's own installer
shows a short menu and asks for a chat password. A first run takes 30 to 60 minutes,
almost all of it compiling and downloading. Steps that are already done are skipped, so
it is safe to run again.

**2. When it says "Connect the Pond", plug the Pond into the Jetson and press Enter.**

It offers the Wi-Fi the Jetson is on, writes the firmware and the Wi-Fi password to
the Pond, and restarts it. This cable step happens once. Later firmware arrives over
Wi-Fi.

**3. Unplug the Pond and use it.** Press **Speak** (or the BOOT button on the side),
talk, press **Done**. The answer streams onto the screen.

## Turning Bloom on and off

Bloom works the same with or without a desktop: over SSH, on a Jetson booted headless, or
from the desktop icon.

| Command on the Jetson | What it does |
| --- | --- |
| `bloom on` | Starts Garden and speech to text, and loads the LLM through Jetson Server (10-30 s) |
| `bloom off` | Stops them and gives the LLM back: the memory is free again |
| `bloom status` | Garden, the LLM, speech to text, start at boot, version |
| `bloom boot on` | Bloom (and the LLM) start when the Jetson starts, even with nobody logged in |
| `bloom update` | Installs the newest Bloom release (`bloom update check` only looks). The dashboard does the same: **Bloom → Check for updates** |
| `bloom logs -f` | Garden's log |

The desktop icon **Bloom Garden** runs `bloom on` and opens the dashboard; right-click it
for "Turn Bloom off". From a Mac: `mac/bloom start` and `mac/bloom stop`.

## Bloom on Jetson Server

[Jetson Server](https://github.com/chanulee/jetson-server) is the platform Bloom runs on.
It runs the LLM (llama.cpp on the GPU), the Jetson Hub website on port 80, power, SSH and
Tailscale settings, and its own updates; manage it with `llm`, Jetson Control or the Hub.
Bloom is an app on top of it, and calls the same functions Jetson Server's own tools use
(`garden/bloom_garden/jetson.py`).

- **One model in memory.** Bloom has no llama-server of its own. `bloom on` asks Jetson
  Server for the LLM: it switches Jetson Server to Bloom's model if another one is set,
  and starts it if it was off. `bloom off` undoes exactly that: it stops the LLM only if
  Bloom started it, and sets the previous model back. Jetson Server's *sleep when idle*
  works too: the model then unloads after quiet minutes and loads again on the next question.
- **Ports.** Jetson Server keeps its own: 80 (Hub), 8080 (LLM, localhost only), 8765 (MCP),
  8766 (chat login). Bloom uses 8775 (Garden) and 8091 (speech to text, localhost only).
- **Memory.** While Bloom is off it uses none. While on, measured: Garden 5 to 10 MB,
  whisper-server with `base.en` about 150 MB plus its share of the GPU, and the LLM, which is
  the large part (2.9 GB for Qwen3.5-4B at load). Together about 3.4 GB of the 7.4 GB. With the
  desktop running that leaves about 1 GB; headless (`llm reboot headless`) leaves 2.5 to 4 GB.
  Do not run another model on Jetson Server at the same time.
- **Shown in the Jetson Hub and Jetson Control.** `bloom` writes `~/.config/jetson-server/apps.d/bloom.json`
  (on every `bloom on`, `bloom update` and install). The Hub's Server list then has a line "Bloom: On / Off",
  and Jetson Control's **Apps** page shows Bloom: on/off, start at boot, version, Restart, Update, the log,
  and Bloom's settings (model, words per minute, pause, opening line, session length, keeping model calls,
  Pond self-updates). It reads and changes them through `bloom app info|set|run`
  (`garden/bloom_garden/app_settings.py`); they are saved in `~/.config/bloom/garden.json` and used from
  Bloom's next start.
- **Updates** work like Jetson Server's: releases are git tags named `v1.2.3` (tags named
  `pond-v1.2.3` are Pond firmware); until the first tag exists, new commits on `main` count.
  `bloom update` and the dashboard's **Check for updates** button only fast-forward, and stop without
  changing anything if files in `~/cb-2` were edited. A copy that `mac/bloom deploy` put there has no git
  history: the first update replaces its files with the newest release once (settings and reflections
  live outside the folder and are kept), and from then on it updates like any other install.
  Jetson Server updates itself separately (Jetson Control > Updates, `llm update`).
  To release Bloom: merge to `main`, then `git tag v0.3.0 && git push origin v0.3.0`.

## Managing it from a Mac

`mac/bloom` installs, deploys, starts and checks the Jetson and the Pond from a Mac on the
same Wi-Fi, over SSH: [`mac/README.md`](mac/README.md). For development Garden can ask the
Gemini API in place of the local model; what is said then leaves the home network as text.

## How a session works

Open `http://<jetson>.local:8775/tree.html` on the Garden's screen and touch a branch,
or **+ new branch**. The session then runs on the Pond:

1. The Pond shows a first question. You speak.
2. The Pond breathes for 8 seconds while Garden transcribes. It then offers three or
   four phrases from what you said. You touch one: the Focus.
3. Garden asks one question at a time about that Focus, in your own voice ("Why did I
   want the pause to end?"). The ring around the screen fills as your answers get more
   specific. After two to four turns comes the fixed question "What if the exact
   opposite of what I just said were true?", and on a branch you have visited before,
   your last closing sentence, word for word.
4. You close with one sentence of your own. It is stored as spoken and becomes a new
   twig on the branch.

The rules behind each step are in [`interaction-v2/README.md`](interaction-v2/README.md).
**The Pond firmware does not run sessions yet.** Until it does, use the Pond in the
browser on the dashboard (`http://<jetson>.local:8775/`): it walks through a whole session, step by step. The firmware still does free turns:

## How a turn works

```text
Pond                                   Garden (Jetson)
────                                   ───────────────
press Speak, talk, press Done
16 kHz mono PCM  ── POST /api/turn ──▶ whisper.cpp  (speech to text, GPU)
                                       llama.cpp    (language model via Jetson Server, streamed, GPU)
wordstream  ◀── one JSON line per ──── {"type":"delta","text":" What"} ...
                piece of the answer
```

- **Finding each other.** Garden advertises `_bloom._tcp` with mDNS (avahi). The Pond
  queries for it, so no IP address is typed. An address can be typed in Pond Settings
  if a router blocks mDNS.
- **Protocol.** Plain HTTP on port 8775: one request per turn, answered with
  newline-delimited JSON as the model produces text. Details: [`PROTOCOL.md`](PROTOCOL.md).
  You can drive it with `curl`.
- **Wordstream.** Rapid serial visual presentation: one word at a time at 270 words
  per minute. One letter of each word, slightly left of its middle, is highlighted and
  always drawn at the exact centre of the screen, so the eyes stay still. Words that
  end a sentence stay 2.2 times longer, a comma 1.5 times, long words 1.3 times.
- **Updates.** Garden holds one Pond firmware image. Pressing **Update Ponds now** in
  the dashboard sends each Pond a signal; a Pond that runs a different build then
  downloads Garden's image into its spare flash slot and restarts into it. If the new
  build crashes before it has joined Wi-Fi, the bootloader returns to the previous one.

## Defaults and where to change them

| Choice | Default | Change it in |
| --- | --- | --- |
| Language model | Qwen3.5-4B Q4_K_M on Jetson Server's `llama-server` | `llm.model` in `~/.config/bloom/garden.json` (a file in Jetson Server's model folder); `BLOOM_LLM=gemma` at install; context size: `llm ctx` |
| Breathing pause | at least 8 seconds | `breath_seconds` in `garden.json` |
| Speech to text | `ggml-base.en` via `whisper-server` | `stt` and `language` in `garden.json` |
| What the model is told | First-person inner voice, one question, at most 45 words | `~/.config/bloom/system_prompt.txt` |
| Reading speed | 270 words per minute | `wpm` in `garden.json` |
| Memory of the conversation | Last 6 exchanges, forgotten after 20 quiet minutes | `history_turns`, `session_idle_minutes` |
| Firmware updates | When you press "Update Ponds now" | `firmware.auto_install: true` makes Ponds install by themselves |

The model choice follows the comparison in [`garden/README.md`](garden/README.md#choosing-the-language-model):
Qwen3.5-4B wrote the most specific questions and told a deep session from a shallow
one. Gemma 4 E2B is the faster fallback.

Measured on the Jetson (Orin Nano Super, 4096 context, 6 December 2026, 20 s of speech):

| Step | Qwen3.5-4B | Gemma 4 E2B |
| --- | --- | --- |
| Speech to text (`base.en`, GPU) | 0.9 s | 0.9 s |
| Phrases to choose from | 3.0 s | 1.6 s |
| One question with its depth score | 2.2 to 3.0 s | 1.5 s |
| Writing speed | 17 to 18 tokens/s | 24 to 29 tokens/s |
| Reading a prompt | 320 to 480 tokens/s | 1200 to 1800 tokens/s |

Every step fits inside the 8 second breath. The model writes its JSON without spaces or line
breaks (`compact_grammar` in `pipeline.py`): pretty-printed, the phrases took 4.2 to 5.4 s on
Qwen, and Gemma ran out of tokens before the JSON closed.

## Known limits of this first version

- **English only on screen.** The Pond font has no Hangul or other non-Latin glyphs,
  and the default speech model is English. Garden reduces the model's text to ASCII
  before sending it.
- **No sound output.** The answer is read, not spoken.
- **Sessions run on Garden and in the browser Pond only.** The Pond firmware has no
  keyword screen, breathing or bar yet.
- **Reflections are stored on the Jetson** in `~/.local/share/bloom/tree.json`, as
  plain text, with the full transcript of every finished session.
- **The firmware has been compiled in CI but not yet run on a device.** Check the
  first-run list in [`pond/README.md`](pond/README.md) on real hardware.
- **Trust is the home network.** Anyone on the Wi-Fi can talk to Garden. Uploading
  firmware needs a token; the dashboard's control buttons only work on the Jetson.

## Layout

```text
install.sh               one-line entry point
garden/install.sh        the setup steps on the Jetson (installs Jetson Server first)
garden/bin/bloom         the Jetson's bloom command: on, off, status, boot, update
garden/flash_pond.py     first USB flash of the Pond, with Wi-Fi
garden/launcher/         desktop icon (a wrapper around bloom on/off)
garden/bloom_garden/     server, turn pipeline, speech to text, dashboard
garden/bloom_garden/jetson.py   how Bloom uses Jetson Server's LLM
mac/bloom                Mac-side tool: install, deploy, status, check, firmware
pond/firmware/           ESP-IDF project
pond/publish.sh          hand a firmware build to Garden
PROTOCOL.md              the Pond and Garden wire format
interaction-v2/          user journey notes for the interaction design
archive/                 earlier generations, kept for reference
```

`archive/` holds work that is no longer developed: `v1/` (the first Pond and Garden
proof), `pony/` (the LILYGO T7-S3 and Mac prototype) and `garden/g4q4-setup` (the
original Gemma 4 setup and benchmarks on the Jetson). See [`archive/README.md`](archive/README.md).
