# 18. Bonded hosts, one live link, and the Mac pipeline

How the Inspire 3 behaves with more than one bonded host, and how the Mac side is wired
so the answer is useful in practice. **Confidence: measured** on one tracker bonded to
three hosts (a Pixel 2 XL, a MacBook Pro and an iPhone), December 2026, except where
marked.

## The bonding model

| Fact | Value |
|---|---|
| Bonds the tracker keeps | all of them. Bonding the Mac did not evict the phone or the iPhone |
| Live BLE connections at once | one. Whoever holds the link, the others wait |
| Re-pairing to switch | never needed. A bond, once created, keeps working |
| Advertising after a host drops | the tracker re-advertises within about 30 seconds |
| Identity on air | peripheral UUID rotates per host; the advertising payload's id field stays the tracker's fixed peer id |

That last row matters. Do not key anything off the macOS peripheral UUID. Key off the
`id=` field in the advertising payload (a fixed UUID, the same on every host), which is stable.

## Switching hosts

**Mac first (the usual case):** just connect. If a phone currently holds the link, either
turn that phone's Bluetooth off, or kill its sync, then wait about 30 seconds for the
tracker to re-advertise, then connect the Mac.

**Phone first:** the Google Health app takes the link the next time it syncs, whether the
Mac is connected or not. Nothing breaks; the Mac's next run simply finds the link taken.
Close the app or turn the phone's Bluetooth off to get the link back.

**Measured failure mode:** connecting while another host holds the link does not error.
The Mac's scan just sees no tracker. The 30 second wait after a disconnect is the fix for
almost every "tracker disappeared" moment. If the tracker stays silent for minutes, tap
the screen to wake it, since heavy connect cycles put it in a low power state.

**Demoted peer:** after a failed mobile data handshake the tracker offers `BOOTSTRAP` to
that peer and not `MD-` (see [9-open-questions.md](9-open-questions.md) item 8). A sync
from another bonded host resets it: measured with the paired iPhone, after which the next
Mac connect was offered `MD-` again.

## The Mac pipeline

Three pieces in the airLocal repo, all running without a phone in the room:

| Piece | File | Job |
|---|---|---|
| reader | `standalone/reader.c` | the whole GoldenGate stack: GattLink, DTLS, CoAP. Builds into `fitbit-air-reader.app` and must be launched through LaunchServices so macOS grants Bluetooth |
| feed | `standalone/live_feed.py` | owns the tracker connection, polls `liveactivity` at 1 Hz, writes JSONL captures and feeds the dashboard |
| dashboard | `dashboard/health.py` | HTTP API on port 8767, merges live samples with the stream buffer |

The feed also has `--json` (one JSON sample per line on stdout), `--parent-pid` (exit when
the parent app dies) and a clean reader shutdown on SIGTERM. The Merach Treadmill HUD app
(`~/merach-t19-bridge`, Settings > Heart) uses those to run the feed as its child and show
a HEART tile, so only one feed should be started at a time.

Launch shape that works (macOS TCC requires LaunchServices, not a bare exec):

```
open -n -W --stdout <out> --stderr <err> \
  --env 'GG_LOG_CONFIG=plist:.level=WARNING' \
  "$PWD/standalone/build/fitbit-air-reader.app" --args watch \
  --device paired:<peer-id> --key-file standalone/private/psk.bin --key-id <key-id>
```

Reader modes: `scan`, `pair`, `read`, `watch`. Read types: `primary`, `sensor`, `live`,
`discovery`, `status`, `outbox`, `sweep`, `raw`. `--path` takes one path,
`--paths` a comma list for sweeps, and a `PUT:`/`POST:`/`DELETE:`/`GET:` prefix picks the
method (GET by default). A query string with `&` is split into one CoAP URI_QUERY option
per part, so `--path 'sync/dump?t=primary&event=MOBILE_X&req=<uuid>'` sends all three
options.

## Stability

A 60 second watch on a worn tracker: 59 of 60 possible samples, heart rate 91 to 102 bpm,
zero stalls. A longer continuous run captured hours of samples. Out of range and back is
handled by the feed loop: the tracker re-advertises, the reader reconnects.

LiveActivity protobuf fields, for reference:

| Field | Meaning |
|---|---|
| 1 | timestamp, seconds |
| 2 | steps |
| 3 | distance, millimetres |
| 4 | calories |
| 5 | elevation |
| 6 | very active minutes |
| 7 | heart rate |
| 8 | heart rate confidence: 0 invalid, 1 tentative, 2 good, 3 microstill |
| 9 | active zone minutes |
| 10 | weekly zone minutes |

Trust the confidence field, not the raw number. A reading with confidence 0 or 1 is not a
heart rate, it is a guess the tracker flagged as one.

## Where history lives instead

The tracker's own archive is second-layer encrypted and nobody has published the key. The
decoded data is already on the phone, in plain SQLite, and one tool exports it. See
[16-phone-data-store.md](16-phone-data-store.md).

## Related

- [7-reproduce.md](7-reproduce.md) for the pairing commands
- [16-phone-data-store.md](16-phone-data-store.md) for history
- [17-coap-surface.md](17-coap-surface.md) for the full path sweep
