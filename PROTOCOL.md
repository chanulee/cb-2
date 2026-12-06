# Pond ↔ Garden protocol, version 2

Version 2 adds sessions. A Pond that only speaks version 1 still works: it gets free turns.

HTTP/1.1 on port 8775, no TLS, home LAN only. Garden is the server.

## Discovery

Garden publishes the mDNS service `_bloom._tcp` on its port. The Pond sends a PTR query
for it and uses the first IPv4 answer. A Garden address typed in Pond Settings
(`host`, `host:port` or `http://host:port`) replaces discovery.

## `GET /api/hello`

Sent by the Pond every 2 seconds while idle (every 3 seconds until Garden is ready).

Request headers: `X-Bloom-Device: pond-a1b2c3`, `X-Bloom-Version: 0.1.0`.

```json
{
  "name": "bloom-garden", "version": "0.2.0", "protocol": 2,
  "ready": true,
  "wpm": 270,
  "breath_seconds": 8,
  "session": null,
  "opening": "What is on my mind right now?",
  "firmware": {
    "version": "0.1.0", "sha256": "64 hex characters", "size": 1630208,
    "url": "/firmware/pond.bin", "auto_install": true
  }
}
```

`ready` is false while the models load; the Pond then shows "Garden is loading its
models" and does not record. `firmware` is `null` when Garden holds no image.
`sha256` is the ELF hash inside the image (`esp_app_desc_t.app_elf_sha256`). The Pond
compares it with its own; if they differ, Garden's build can be installed. That
happens when Garden pushes (below), or at this check-in when `auto_install` is true.

Garden remembers the address each hello came from. That is how it reaches the Pond.

`session` is the session open on this Pond (the object described under Sessions), or
`null`. A session started on the Garden's tree screen is handed to the first Pond that
says hello, so a Pond should say hello every second or two while it is idle and docked.
`breath_seconds` is the shortest time the Pond breathes between the person's words and
the next prompt, however fast Garden answered.

## `POST /api/turn`

Body: the recording as raw PCM, signed 16-bit little-endian, 16 kHz, mono, at most
90 seconds. `Content-Length` or chunked transfer encoding. Header `X-Bloom-Device`
selects the conversation memory.

Response: `200`, `Content-Type: application/x-ndjson`, chunked. One JSON object per
line, sent as soon as it exists:

| Line | Meaning |
| --- | --- |
| `{"type":"stage","stage":"transcribing"}` | speech to text has started |
| `{"type":"transcript","text":"I kept putting off a call."}` | what was heard |
| `{"type":"stage","stage":"thinking"}` | the language model has started |
| `{"type":"delta","text":" It seems"}` | next piece of the answer; concatenate all of them |
| `{"type":"done","text":"…","timing":{"stt_ms":410,"first_word_ms":980,"total_ms":2600}}` | complete answer |
| `{"type":"error","message":"I did not catch any words. Try again."}` | the turn ended; show the message |

Every stream ends with exactly one `done` or `error`. `delta` text is printable ASCII
only. Receivers must ignore types they do not know.

Try it without a Pond:

```bash
curl -N -X POST --data-binary @speech.raw http://jetson.local:8775/api/turn
curl -N -X POST -d '{"text":"I kept putting off a call."}' http://jetson.local:8775/api/text
```

`POST /api/text` takes `{"text": "..."}` in place of audio and answers with the same stream.

## Sessions

A session is one pass through the journey in `interaction-v2/README.md`. Garden owns
the order of the steps; the Pond shows what it is given and sends back speech or a choice.

| Request | Body | Answer |
| --- | --- | --- |
| `GET /api/tree` | | `{"branches":[{"id","name","sessions":[{"date","focus","closing","depth"}]}],"sessions":[…open sessions…]}` |
| `POST /api/session/start` | `{"branch": "<id>" or null}`; from the Garden screen add `"for_pond": true` | `{"device","session"}` |
| `POST /api/turn`, `POST /api/text` | speech, as for a free turn | event stream, below |
| `POST /api/session/focus` | `{"keyword":"said yes right away"}` | event stream |
| `POST /api/session/finish` | `{}` (the long press) | `{"session"}`, now at the closing question |
| `POST /api/session/cancel` | `{}` or `{"device":"pond-a1b2c3"}` | `{"ok":true}`; nothing is saved |
| `POST /api/flag` | `{}` or `{"note":"..."}` | `{"ok":true,"call","reply"}`: the last question shown on this Pond is marked as one the person rejects; `404` when none was shown |

The session object:

```json
{"id":"3f9a12cd","stage":"speak","kind":"socratic","prompt":"Why did I want the pause to end?",
 "progress":41,"keywords":["said yes right away","four weeks"],"focus":"said yes right away",
 "branch":"b81c02aa","branch_name":"said yes right away"}
```

`stage` says what the Pond does next: `speak` (show `prompt`, then record), `choose`
(show `keywords` as buttons, send the chosen one to `/api/session/focus`), `done`.
`kind` is the step: `opening`, `socratic`, `counter`, `compare`, `closing`, `done`.
`progress` is the bar, 0 to 100.

While a session is open, the turn stream carries two more line types, and `done`
carries the session:

| Line | Meaning |
| --- | --- |
| `{"type":"keywords","items":["said yes right away","four weeks"]}` | phrases from the person's own speech to choose from |
| `{"type":"progress","depth":41}` | new value of the bar |
| `{"type":"delta","text":"Why did I want the pause to end?"}` | the next prompt, whole |
| `{"type":"done","text":"…","session":{…},"timing":{…}}` | the step is complete; `session.stage` says what comes next |

After the closing sentence, `delta` is the person's own sentence (shown back once) and
`session.stage` is `done`. The branch has then grown; `GET /api/tree` shows it.

```bash
G=http://jetson.local:8775; H='X-Bloom-Device: pond-test'
curl -X POST -H "$H" -d '{"branch":null}' $G/api/session/start
curl -N -X POST -H "$H" -d '{"text":"I said yes right away. It needs four weeks."}' $G/api/text
curl -N -X POST -H "$H" -d '{"keyword":"said yes right away"}' $G/api/session/focus
```

## Firmware

- `GET /firmware/pond.bin` returns the application image (`build/bloom-pond.bin`).
- `POST /api/firmware` with header `X-Bloom-Token` and the image as body replaces it.
  The token is `upload_token` in `~/.config/bloom/garden.json`. Adding the header
  `X-Bloom-Push: 1` also pushes it to the Ponds.

The Pond listens on port 80 for the push:

- `POST http://<pond>/api/update` makes the Pond ask `/api/hello` at once and install
  Garden's build if it differs from its own. A Pond that is mid-turn installs as soon
  as it is idle. The call carries no firmware and no URL: the image always comes from
  the Garden the Pond already uses. Answer: `{"id":"pond-a1b2c3","version":"0.1.0","sha256":"…"}`.
- `GET http://<pond>/api/info` returns the same object.

Garden sends the push to every Pond that said hello in the last two minutes.

## Dashboard

`GET /` and `GET /api/status` serve the dashboard. `GET /tree.html` is the tree screen
The dashboard includes a Pond that runs in the browser (`/pond.html` leads there). It starts sessions in its own name (`X-Bloom-Device: pond-browser`) and never sends a hello, so it never takes a session meant for a real Pond. `POST /api/control/{quit,
restart-models,forget,fetch-firmware,push-firmware,delete-branch}` are accepted from the Jetson itself only.
