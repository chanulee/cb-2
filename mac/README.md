# Running Bloom from a Mac

`mac/bloom` manages the Jetson (Garden, speech to text, and the LLM it borrows from
[Jetson Server](https://github.com/chanulee/jetson-server)) and the Pond from a Mac on the
same Wi-Fi. It needs the Python that is already on the Mac, plus `ssh` and `rsync`.
Nothing model-related is installed on the Mac.

```text
Mac  ── SSH ──────────────▶ Jetson   install, deploy, start, stop, logs, settings
Mac  ── HTTP :8775 ───────▶ Garden   status, protocol check, firmware upload
Mac  ── SSH tunnel ───────▶ Garden   dashboard buttons; model servers for `bloom local`
Mac  ── USB-C ────────────▶ Pond     first flash, serial monitor
Pond ── HTTP :8775 ───────▶ Garden   hello, speech, sessions, firmware download
```

## First time

On the Jetson, once: `sudo apt install -y openssh-server`. Then on the Mac, one line:

```bash
curl -fsSL https://raw.githubusercontent.com/chanulee/cb-2/main/mac/install.sh | bash
```

It downloads Bloom to `~/cb-2`, adds the `bloom` command and runs `bloom setup`, which
asks one question at a time. A step-by-step manual in Korean: [`SETUP.ko.md`](../SETUP.ko.md).
The same steps by hand, from a checkout:

```bash
mac/bloom find                            # lists what answers on this Wi-Fi
mac/bloom connect <user>@<address>        # remembers it; says how to add an SSH key
mac/bloom install                         # copies this checkout, runs garden/install.sh (30-60 min; installs Jetson Server first if needed)
mac/bloom key                             # optional: paste a Gemini API key
mac/bloom check                           # walks the Pond protocol end to end
```

`install` asks for the Jetson password, for `sudo`; on a Jetson without Jetson Server it also
runs Jetson Server's installer, which shows a short menu and asks for a chat password. It
skips flashing; flash the Pond from the Mac instead (below). On the Jetson itself, Bloom is
then turned on and off with `bloom on` / `bloom off` (see the main README).

## Every day

| Command | Does |
| --- | --- |
| `mac/bloom deploy` | copy this checkout to the Jetson and restart Garden. No commit or push needed. |
| `mac/bloom status` | models, Ponds that said hello, firmware held, last turn with timings |
| `mac/bloom start` / `stop` / `restart` | `bloom on` / `bloom off` on the Jetson: Garden, speech to text, and the LLM borrowed from Jetson Server. `restart --models` restarts only the model servers. |
| `mac/bloom logs -f` | Garden's log. `logs llm` shows Jetson Server's llama-server journal, `logs stt` the speech server's output. |
| `mac/bloom config wpm 300` | change `~/.config/bloom/garden.json` on the Jetson (`llm.temperature`, `breath_seconds`, ...). `config` alone prints it, `--unset` returns a key to its default. |
| `mac/bloom open tree.html` | a Garden page in the Mac's browser, through the tunnel, so the control buttons work |
| `mac/bloom backup` | copy the tree (finished sessions, the person's words) to `~/.local/share/bloom-mac/backups` |

## Language model: local or Gemini

| Command | Does |
| --- | --- |
| `mac/bloom key` | asks for a Gemini API key (hidden), stores it on the Jetson, switches Garden to Gemini |
| `mac/bloom key --remove` | deletes the key, back to the local model |
| `mac/bloom model` | shows the model in use. `model local`, `model gemini [id]` switch. |

The key travels on SSH's standard input, so it is in no command line or shell history,
and it is not kept on the Mac. On the Jetson it is in `~/.config/bloom/garden.json`,
readable by its user only. With Gemini, what the person says leaves the home network
as text; speech to text stays on the Jetson, and Jetson Server's LLM is not borrowed.

Every model call (what was sent, what came back) is appended to
`~/.local/share/bloom/calls.jsonl` on the Jetson, and a question marked with **Strange
question** on the browser Pond adds a `flag` line. This is the material for fine-tuning
a local model. `mac/bloom backup` copies it to the Mac; `"record_calls": false` in
`garden.json` turns it off.

## Testing the Garden-Pond connection

`mac/bloom check` does what a Pond does, in order, and stops being green where it breaks:

1. Garden answers `/api/hello` and its models are loaded.
2. A spoken free turn: the Mac's `say` voice becomes 16 kHz PCM and goes to `/api/turn`,
   the path a Pond's microphone takes. It prints what whisper heard, the answer, and the
   three timings.
3. A session: start, speak, choose a phrase, first question. It checks that every
   offered phrase is in the person's own words and that the question is in the first
   person. The session is cancelled, so the tree does not change.
4. Each Pond that said hello in the last two minutes is asked for its firmware build,
   which is compared with the one Garden holds.

`--url http://127.0.0.1:8775` checks another Garden, for example a mock one on the Mac.

## Pond firmware

| Command | Does |
| --- | --- |
| `mac/bloom fw build` | build with ESP-IDF if it is installed, otherwise in the Docker image CI uses |
| `mac/bloom fw publish` | upload the build to Garden, which pushes it to the Ponds over Wi-Fi |
| `mac/bloom push` | push the firmware Garden already holds |
| `mac/bloom fw flash` | first flash over USB-C, with the Wi-Fi name and password. `--garden` also stores the Jetson's address, for routers that block mDNS. |
| `mac/bloom fw monitor` | the Pond's serial log (leave with Ctrl-]) |

`fw flash` and `fw monitor` create `~/.local/share/bloom-mac/venv` with `esptool` the
first time.

## Garden on the Mac, models on the Jetson

```bash
mac/bloom local            # http://127.0.0.1:8775, restart it after editing Python
mac/bloom local --lan      # also reachable by a Pond (type the Mac's address in Pond Settings)
```

For working on Garden's screens and session logic without deploying each change. It
opens the SSH tunnel and points `llm.url` and `stt.url` at it
(`~/.config/bloom/garden-mac.json`). Its tree is separate from the Jetson's
(`~/.local/share/bloom-mac`).

## What is stored on the Mac

`~/.config/bloom/mac.json` holds the SSH target, the address for HTTP, the port and the
checkout folder on the Jetson. No password or token is stored; the firmware upload
token is read from the Jetson over SSH each time.
