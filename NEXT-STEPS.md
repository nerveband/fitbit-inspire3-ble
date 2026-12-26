# Next steps

State of the work, the open threads, and the exact commands to resume each one. Written so that a
future session, human or agent, can pick this up cold.

Last confirmed state, December 2026. Repo `nerveband/fitbit-inspire3-ble`, branch `main`.

## Where things stand

| Area | State |
|---|---|
| Protocol | mapped. Layers, parameters, packet layouts, `docs/2` to `docs/4` |
| GATT | fully enumerated, `docs/3` |
| Key extraction | done on a rooted Pixel 2 XL running LineageOS 22.2, `docs/5` |
| Mac pairing | done. The Mac is a bonded host, DTLS verified, `docs/18` |
| Live data | done. Phone free, 1 Hz heart rate for hours, `docs/18` |
| Multi-host | done. All three hosts stay bonded, one live link at a time, `docs/18` |
| CoAP surface | swept from a bonded Mac, `docs/17` |
| Phone data store | done. Decoded sleep, HR, steps, daily scores in `cca-storage`, exported, `docs/16` |
| Stored archive | pullable, still encrypted, `docs/11` and `docs/12` |
| Apps, firmware | closed, `docs/13` |
| Health Connect | measured, `docs/15` |

One sentence: live data is solved on the Mac, history is solved through the phone's own
database, and the only things left are a CoAP query variant and optional nice to haves.

## Thread 1: `sync/dump?t=primary` and `t=sc` (open)

The app sends `event=` alongside `t=` on megadump requests
(`CoapMegadumpDeviceResource.java:119`), built as `"MOBILE_" + label` (`qgb.java:445`).
A bare `t=primary` returns 4.02 with a 26 byte `gg.proto.errordetails` body, code 246.
Meanwhile `sync/status` reports `background.full.outstanding = true`.

1. Add second query option support to the reader's sweep path parser, or a POST mode that
   sends a `SyncRequest` protobuf body (`eventType` string field 1).
2. Try `sync/dump?t=primary&event=MOBILE_<label>` and `sync/dump?t=sc&event=MOBILE_<label>`.
3. Capture whatever comes back and compare with the `t=app` dump envelope.

**What it would buy:** likely more of the same ciphertext, since the dump envelope key is
not published. Treat as protocol completeness, not a data unlock.

## Thread 2: live feed operations (routine)

The reader and feed live in `~/fitbit-airlocal` (see `docs/18` for the pipeline map).

```
cd ~/fitbit-airlocal
nohup uv run python standalone/live_feed.py --samples-per-session 1000 --timeout 1200 \
  > /tmp/fitbit-live-feed.log 2>&1 &
echo $! > /tmp/fitbit-live-feed.pid
curl -s http://127.0.0.1:8767/api/state | head
```

Before a Mac session: turn Android Bluetooth off or close the Google Health app, wait about
30 seconds for the tracker to re-advertise, then start. Only one host holds the link at a
time.

**Resilience to test when convenient:** Mac sleep and wake, walking out of range and back,
and whether the tracker peripheral UUID stays put across reconnects.

## Thread 3: phone data export (done, repeat for fresh data)

```
adb root
adb shell "cd /data/data/com.fitbit.FitbitMobile && tar -cf - databases/accounts" > app.tar
tar -xf app.tar
python3 tools/export_phone_data.py --db databases/accounts/2/cca-storage --out local/export.json
```

Export into `local/`, never into git. Details and the type map are in `docs/16`.

## Thread 4: the archive envelope key (optional)

The dump ciphertext is a second key, not the transport key. The plaintext already sits on
the phone in `cca-storage`, so this thread is only interesting for reading the tracker's
archive without a phone. Details in `docs/11`.

1. Dump **every** entry in the phone's BKS key store, not just the mobile data key.
2. Test each against a captured dump:

```
python3 tools/try_dump_key.py local/dump.raw local/dump2.raw --key-file candidate.bin
```

**Kill criterion.** If the store holds one key, and no candidate scores a hit, stop.

## Thread 5: iPhone takeover (needs the user's go ahead)

The iPhone is bonded. Whether its Google Health app can take the live link after the Mac
has bonded was never tested. The user turned iPhone Bluetooth off by choice; ask before
changing it. Do not factory reset or unpair the Inspire 3, since that rotates the key.

## Gotchas that cost time

1. The tracker **stops advertising** after roughly fifteen to twenty connect and abort cycles.
   A tap or movement brings it back. Batch work into one session, which is why sweep mode exists.
2. After a host drops the link, the tracker takes **about 30 seconds** to re-advertise.
3. The macOS peripheral UUID **rotates**; the advertised `id=` field is the stable identity.
4. The tracker chooses its **PSK identity** per peer state, and both `BOOTSTRAP` and
   `MD-<id>-<expiry>` were seen in the same hour.
5. The reader **segfaults on exit**. Harmless, output is complete, exit code 139.
6. The reader prints `Saved 0 bytes` before a sweep finishes. Check the file size afterwards.
7. Launch the reader through `open -n -W ... --args` so macOS grants Bluetooth.
8. Pushing to GitHub needs the credential helper, because the SSH agent is unavailable:

```
git -c credential.helper='!gh auth git-credential' push https://github.com/nerveband/fitbit-inspire3-ble.git main
```

9. Only one Golden Gate owner at a time. The app and a Mac take turns.

## Environment, so you can resume

| Thing | Where |
|---|---|
| this repo | `~/fitbit-inspire3-re`, published as `nerveband/fitbit-inspire3-ble` |
| reader and live feed | `~/fitbit-airlocal`, built at `standalone/build/fitbit-air-reader.app` |
| keys and binding | `~/fitbit-airlocal/standalone/private/`, mode 0600, never in git |
| captures and dumps | `~/fitbit-airlocal/captures/`, ignored |
| phone app data copy | `/tmp/fitbit-phone-data/`, mode 700, contains personal health data |
| decompiled app 5.14.1 | `/tmp/fitbit514/sources` |
| test phone | Pixel 2 XL `712KPSL1191438`, LineageOS 22.2, rooted, `adb -d` |

Rebuild the reader after editing it:

```
cd ~/fitbit-airlocal
uv tool run --from cmake==3.31.6 cmake --build standalone/build --target fitbit-air-reader --parallel 6
```

## Definition of done

| Goal | Done when |
|---|---|
| live local data | done: Mac bonds, `watch` records 1 Hz heart rate phone free |
| history on the Mac | done: `export_phone_data.py` writes sleep stages, HR rollups, daily scores |
| full CoAP surface | `t=primary` and `t=sc` answer with dumps instead of 4.02 |
| archive plaintext | optional: a key candidate scores a hit in `try_dump_key.py` |
