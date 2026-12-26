# 17. The CoAP surface of the Inspire 3, as measured

A full sweep of the CoAP paths named in the app, sent from a bonded Mac over the open
source stack with the mobile data key. **Confidence: measured**, one session, one device
(Inspire 3, one peer id), Google Health 5.14.1, December 2026.

The sweep tool is the reader's `--type sweep` mode: each path gets its own CoAP request
over the same DTLS session, and the responses are concatenated in path order into one
capture file. The path order and byte counts below reproduce the 9536 byte file exactly.

## Results

Codes are CoAP response codes. Sizes are body bytes.

| Path | Method | Code | Body | Reading |
|---|---|---|---|---|
| `sync/dump?t=app` | GET | 2.05 | 645 | encrypted dump, app data |
| `sync/dump?t=pair` | GET | 2.05 | 181 | encrypted dump, pairing data |
| `sync/dump?t=dksync` | GET | 2.05 | 7730 | encrypted dump, domain key sync, largest block |
| `sync/dump?t=configSync` | GET | 2.05 | 869 | encrypted dump, config |
| `sync/dump` (no query) | GET | 2.05 | 10661 | encrypted dump, the whole archive |
| `sync/dump?t=primary` | GET | 4.02 | 26 | refused, error protobuf, code 246 |
| `sync/dump?t=sc` | GET | 4.02 | 26 | refused, same error |
| `sync/status` | GET | 2.05 | 6 | protobuf: background full sync outstanding = true |
| `sync/config` | GET | 2.05 | 9 | protobuf: background full sync enabled, interval 900 s |
| `liveactivity` | GET | 2.05 | 29 | protobuf: the current LiveActivity sample |
| `app/outbox` | GET | 2.05 | 0 | empty |
| `app/inbox/status` | GET | 2.05 | 0 | empty |
| `time` | GET | 2.05 | 13 | protobuf: tracker clock |
| `bond/control` | GET | 2.05 | 2 | protobuf: bond state 0 |
| `md/3d02` | GET | 4.05 | 0 | method not allowed |
| `md/1802` | GET | 4.04 | 0 | not found |
| `sb/reply` | GET | 4.04 | 0 | not found |
| `sb/records` | GET | 4.04 | 0 | not found |
| `sb/delete-records` | GET | 4.04 | 0 | not found |
| `events` | GET | 4.04 | 0 | not found |
| `sync/request` | GET | 4.04 | 0 | not found |
| `eventsSecure` | GET | 4.04 | 0 | not found |
| `pair/display` | GET | 4.04 | 0 | not found on GET; the app uses PUT |
| `wifi/op/status` | GET | 4.04 | 0 | not found |

## The error body

Both 4.02 replies carry the same 26 byte protobuf:

```
0a 15 "gg.proto.errordetails" 10 f6 01
```

Field 1 is the type name `gg.proto.errordetails`, field 2 is varint 246. So the refusal
is a structured GoldenGate error, not a generic CoAP rejection. What 246 means is **open**:
it is not named in the decompiled app.

## Why `t=primary` and `t=sc` are refused

The app never sends those bare queries. `CoapMegadumpDeviceResource.java` lines 116 and
119 add both the type option and an `event=` option:

```java
builder.addUriQueryOption(new UriQueryOption(pooVar.value));
builder.addUriQueryOption(new UriQueryOption("event=".concat(syncRequest.getEventType())));
```

and the sync request builder sets that string from a prefix plus a caller label
(`qgb.java:445`, `qbn.java:475`):

```java
builder.setEventType("MOBILE_".concat(str));
```

The protobuf `SyncRequest` has an `eventType` string field and a `EventType` enum
(`WEAR_MOBILE_REQUEST = 10`, `WEAR_DAILY_SLEEP = 11`, and so on), but the wire value the
tracker sees is the string option. So the next test is a dump request with both options,
for example `sync/dump?t=primary&event=MOBILE_...`, and a `POST` variant carrying a
`SyncRequest` body. The reader does not send query options yet; **open**.

One clue that primary data is pending: `sync/status` reports
`background.full.outstanding = true`, and `sync/config` reports full sync enabled every
900 seconds. The tracker believes it has primary data waiting to go.

## Envelopes seen in the sweep

All 2.05 dump bodies are the tracker's second-layer ciphertext, not protobuf:

| Dump | First 5 bytes | Body after 21 byte prefix | Multiple of 16 |
|---|---|---|---|
| `t=app` | `03 04 00 00 02` | 624 | yes |
| `t=pair` | `03 04 00 00 02` | 160 | yes |
| `t=dksync` | `05 04 00 00 02` | 7709 | no (different format) |
| `t=configSync` | `03 04 00 00 02` | 848 | yes |
| plain `/sync/dump` | `03 04 00 00 02` | 10640 | yes |

So the `03 04 00 00 02` envelope holds for the main dumps, and the first byte varies by
dump class. `t=dksync` is the odd one: 7730 bytes with a `05` lead byte and no block
alignment. **Open**: whether it is a different cipher mode or a framed key-sync container.

The plain dumps carry the same 21 byte prefix as the sweep dumps and as the app's cached
`cache/sync-*.bin` files, which ties all three together.

## Small plaintext resources

Decoded with the field numbers in the app's protobuf classes:

**`sync/status`**, 6 bytes, `0a 04 0a 02 08 01`:

```
1 { 1 { 1: true } }
```

**`sync/config`**, 9 bytes, `0a 07 0a 05 08 01 10 84 07`:

```
1 { 1 { 1: true, 2: 900 } }
```

Field 2 as a varint is 900, matching the app's background sync interval.

**`bond/control`**, 2 bytes, `08 00`: field 1 varint 0. Not in bonding mode.

## How to reproduce

From a Mac with the reader built and the tracker advertising, Android Bluetooth off so
only one host holds the link:

```
open -n -W --stdout /tmp/sweep.out --stderr /tmp/sweep.err \
  --env 'GG_LOG_CONFIG=plist:.level=WARNING' \
  "$PWD/standalone/build/fitbit-air-reader.app" --args read --type sweep \
  --paths "sync/dump?t=app,sync/dump?t=pair,sync/dump?t=dksync,sync/dump?t=configSync,sync/status,sync/config,liveactivity,app/outbox,app/inbox/status,time,bond/control,md/3d02,md/1802,sb/reply,sb/records,sb/delete-records,events,sync/request,eventsSecure,pair/display,wifi/op/status" \
  --device paired:<peer-id> --key-file standalone/private/psk.bin --key-id <key-id> \
  --output captures/dumps/sweep-<ts>.bin --timeout 240
```

The reader prints `Saved 0 bytes` before the sweep finishes; check the file size after.
Segment the capture by the body sizes in the table above (the two 26 byte errors come
before the 2.05 bodies).

## Related

- [3-gatt-map.md](3-gatt-map.md) for the transport under CoAP
- [11-crypto-notes.md](11-crypto-notes.md) for the dump envelope
- [16-phone-data-store.md](16-phone-data-store.md) for where the decoded data lives
- [9-open-questions.md](9-open-questions.md) for the open items this sweep leaves
