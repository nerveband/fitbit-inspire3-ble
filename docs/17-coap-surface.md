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
is a structured GoldenGate error, not a generic CoAP rejection. The number 246 is not named
in the decompiled app; given the 4.02 code and the option experiments below, it most likely
means "unsupported sync type" (**likely**, not confirmed).

## Why `t=primary` and `t=sc` are refused

The app adds more than one query option to a megadump request
(`CoapMegadumpDeviceResource.java:116` to `124`):

```java
outgoingRequestBuilder.option(new UriQueryOption(pooVar.value));
outgoingRequestBuilder.option(new UriQueryOption("event=".concat(String.valueOf(syncRequest.getEventType()))));
outgoingRequestBuilder.option(new UriQueryOption("req=".concat(uuid.toString())));
```

The event string is built as `"MOBILE_" + label` (`qgb.java:445`, `qbn.java:475`). The
reader was changed to split a query on `&` into one CoAP URI_QUERY option per part, and
the following were then sent in one bonded session. **Measured:**

| Path | Code | Body |
|---|---|---|
| `sync/dump?t=primary` | 4.02 | 26 |
| `sync/dump?t=primary&event=MOBILE_USER_INITIATED` | 4.02 | 26 |
| `sync/dump?t=primary&event=MOBILE_TODAY_APP_LOAD` | 4.02 | 26 |
| `sync/dump?t=primary&event=MOBILE_GLOBAL_PERIODIC` | 4.02 | 26 |
| `sync/dump?t=primary&event=MOBILE_DATA_FLOW_FETCH_REQUEST` | 4.02 | 26 |
| `sync/dump?t=primary&event=MOBILE_TIME_ZONE_CHANGED` | 4.02 | 26 |
| `sync/dump?t=primary&event=MOBILE_DAILY_SLEEP` | 4.02 | 26 |
| `sync/dump?t=primary&event=MOBILE_` | 4.02 | 26 |
| `sync/dump?t=primary&event=MOBILE_USER_INITIATED&req=<uuid>` | 4.02 | 26 |
| `sync/dump?t=primary&event=MOBILE_TODAY_APP_LOAD&req=<uuid>` | 4.02 | 26 |
| `sync/dump?t=primary&req=<uuid>` | 4.02 | 26 |
| `sync/dump?t=primary&event=WEAR_DAILY_SLEEP&req=<uuid>` | 4.02 | 26 |
| `sync/dump?t=primary&event=WEAR_TODAY_SYNC_BUTTON&req=<uuid>` | 4.02 | 26 |
| `sync/dump?t=sc` | 4.02 | 26 |
| `sync/dump?t=sc&event=MOBILE_USER_INITIATED` | 4.02 | 26 |
| `sync/dump?t=sc&event=MOBILE_DAILY_SLEEP` | 4.02 | 26 |
| `sync/dump?t=sc&event=MOBILE_` | 4.02 | 26 |
| `sync/dump?t=sc&event=MOBILE_USER_INITIATED&req=<uuid>` | 4.02 | 26 |
| `sync/dump?t=app&event=MOBILE_USER_INITIATED&req=<uuid>` | 2.05 | 629 |
| `sync/dump?t=app&req=<uuid>` | 2.05 | 629 |
| `sync/dump?t=dksync&event=MOBILE_X&req=<uuid>` | 2.05 | 16994 |

The controls prove the extra options are parsed and accepted: `t=app` still returns a dump
with both options attached, and `t=dksync` returns a dump with them too. Only `t=primary`
and `t=sc` are refused, and the refusal does not change with any event label or with
`req=`.

**Conclusion (measured, likely cause):** on this Inspire 3 firmware, the tracker does not
accept the `t=primary` or `t=sc` option values, so those dump classes are unavailable to a
bonded client. The app itself treats 4.00 (Bad Request) and 4.01 (Unauthorized) as a cue to
retry a plain `/sync/dump`, but not 4.02 (Bad Option), so it would see the same refusal.
The likely reading is that primary and sensor-compressed dumps belong to other products or
firmware, not this one.

**Correction from the first pass:** the earlier idea that a missing `event=` explained the
4.02 is disproved. The error is specific to the option value.

## The dksync dump grew between sessions

**Measured:** the same `t=dksync` request returned 7730 bytes in the first sweep and 16994
bytes about fifteen minutes later, with the same leading bytes (`05 04 00 00 02`, then a
counter byte that changed from `36` to `40`, then `35 2e 52` and the device bytes). The
`t=app` dump moved from 645 to 629 bytes in the same window. So both dumps change as the
tracker accumulates data, which fits cached sync payloads waiting for upload. The `05`
lead byte and the lack of block alignment still set dksync apart from the `03` envelope.

One clue that primary data is pending: `sync/status` reports
`background.full.outstanding = true`, and `sync/config` reports full sync enabled every
900 seconds. That state did not make `t=primary` acceptable.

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

Query strings with `&` are split into one CoAP URI_QUERY option per part, which is how the
`event=` and `req=` tests were sent. The same works in single path mode:

```
--type raw --path 'sync/dump?t=app'
--type raw --path 'sync/dump?t=primary&event=MOBILE_USER_INITIATED&req=<uuid>'
```

Before this change the reader sent the whole `a=1&b=2` string as one option and `--path`
did not split `?` at all, so a path with a query came back 4.04.

## Related

- [3-gatt-map.md](3-gatt-map.md) for the transport under CoAP
- [11-crypto-notes.md](11-crypto-notes.md) for the dump envelope
- [16-phone-data-store.md](16-phone-data-store.md) for where the decoded data lives
- [9-open-questions.md](9-open-questions.md) for the open items this sweep leaves
