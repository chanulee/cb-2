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
| Job | Button, microphones, wordstream display | Speech to text, language model, firmware updates |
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

It asks for your password once, then works through seven steps: system packages, CUDA
and swap, llama.cpp with the Qwen3.5-4B model (2.7 GB), whisper.cpp with its
`base.en` model, the desktop icon, the Pond firmware, and starting Garden. A first run
takes 30 to 60 minutes, almost all of it compiling and downloading. Steps that are
already done are skipped, so it is safe to run again.

**2. When it says "Connect the Pond", plug the Pond into the Jetson and press Enter.**

It offers the Wi-Fi the Jetson is on, writes the firmware and the Wi-Fi password to
the Pond, and restarts it. This cable step happens once. Later firmware arrives over
Wi-Fi.

**3. Unplug the Pond and use it.** Press **Speak** (or the BOOT button on the side),
talk, press **Done**. The answer streams onto the screen.

After a reboot of the Jetson, double-click **Bloom Garden** on the desktop. It starts
the models and opens the dashboard; closing the browser does not stop it. Right-click
the icon and choose "Stop Bloom Garden", or press "Quit Garden" in the dashboard, to
free the memory. `./garden/install.sh --autostart` makes it start at every login.

## Managing it from a Mac

`mac/bloom` installs, deploys, starts and checks the Jetson and the Pond from a Mac on the
same Wi-Fi, over SSH: [`mac/README.md`](mac/README.md). For development Garden can ask the
Gemini API in place of the local model; what is said then leaves the home network as text.

## How a session works

Open `http://<jetson>.local:8765/tree.html` on the Garden's screen and touch a branch,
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
browser: `http://<jetson>.local:8765/pond.html`. The firmware still does free turns:

## How a turn works

```text
Pond                                   Garden (Jetson)
────                                   ───────────────
press Speak, talk, press Done
16 kHz mono PCM  ── POST /api/turn ──▶ whisper.cpp  (speech to text, GPU)
                                       llama.cpp    (language model, streamed, GPU)
wordstream  ◀── one JSON line per ──── {"type":"delta","text":" What"} ...
                piece of the answer
```

- **Finding each other.** Garden advertises `_bloom._tcp` with mDNS (avahi). The Pond
  queries for it, so no IP address is typed. An address can be typed in Pond Settings
  if a router blocks mDNS.
- **Protocol.** Plain HTTP on port 8765: one request per turn, answered with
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
| Language model | Qwen3.5-4B Q4_K_M via `llama-server`, 4096 token context | `llm` in `~/.config/bloom/garden.json`; `BLOOM_LLM=gemma` at install |
| Breathing pause | at least 8 seconds | `breath_seconds` in `garden.json` |
| Speech to text | `ggml-base.en` via `whisper-server` | `stt` and `language` in `garden.json` |
| What the model is told | First-person inner voice, one question, at most 45 words | `~/.config/bloom/system_prompt.txt` |
| Reading speed | 270 words per minute | `wpm` in `garden.json` |
| Memory of the conversation | Last 6 exchanges, forgotten after 20 quiet minutes | `history_turns`, `session_idle_minutes` |
| Firmware updates | When you press "Update Ponds now" | `firmware.auto_install: true` makes Ponds install by themselves |

The model choice follows the comparison in [`garden/README.md`](garden/README.md#choosing-the-language-model):
Qwen3.5-4B wrote the most specific questions and told a deep session from a shallow
one. Its speed on the Jetson has not been measured yet; Gemma 4 E2B is the faster fallback.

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
garden/install.sh        the seven setup steps on the Jetson
garden/flash_pond.py     first USB flash of the Pond, with Wi-Fi
garden/launcher/         desktop icon and start script
garden/bloom_garden/     server, turn pipeline, model processes, dashboard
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
