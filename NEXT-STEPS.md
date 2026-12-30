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
database, the CoAP surface and the key store are fully swept, demotion recovery is measured
(a sync from another bonded host), and what is left are optional nice to haves.

## Thread 1: `sync/dump?t=primary` and `t=sc` (closed)

The reader now splits `&`-separated queries into one CoAP URI_QUERY option per part, so the
app's full option set (`t=`, `event=`, `req=`) can be sent. Tested in one bonded session:
`t=primary` and `t=sc` still return 4.02 (Bad Option) with error code 246 across seven
`event=` labels and with a UUID `req=`, while `t=app` and `t=dksync` return dumps with the
same options attached. Conclusion: the option value is refused on this firmware, and these
dump classes are not available to a bonded Mac. See `docs/17`.

**What it would buy if another product accepts it:** likely more of the same ciphertext,
since the dump envelope key is not published. Not a data unlock.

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

## Thread 4: the archive envelope key (closed, kill criterion met)

The dump ciphertext is a second key, not the transport key. The plaintext already sits on
the phone in `cca-storage`, so this thread was only interesting for reading the tracker's
archive without a phone.

Measured closure, December 2026: the phone's BKS store holds exactly two entries, the
device record's primary and secondary keys (`qjk.java` writes both). Both were tested with
`tools/try_dump_key.py` against the plain, `t=app`, `t=pair`, `t=configSync` and `t=dksync`
dumps in ECB, CBC and CTR modes. No hit on any body. The envelope key is not in the app's
store. The remaining candidates are the firmware image or a decoded backend reply, and the
practical route stays `cca-storage` (see `docs/11`).

## Thread 5: iPhone takeover (needs the user's go ahead)

The iPhone is bonded. Whether its Google Health app can take the live link after the Mac
has bonded was never tested. The user turned iPhone Bluetooth off by choice; ask before
changing it. Do not factory reset or unpair the Inspire 3, since that rotates the key.

## Thread 6: bootstrap demotion recovery (measured, closed)

Measured December 2026: a wrong key test demoted the Mac to `BOOTSTRAP`, and the tracker
did not revert on its own for over twenty minutes. Recovery measured: the paired iPhone ran
a Google Health sync, its Bluetooth was turned off, the tracker was tapped to wake, and the
next Mac connect offered `MD-<key id>-<expiry>` again with DTLS verified. A sync from any
bonded host restores the peer's mobile data offer. Do not unpair or factory reset.

## Gotchas that cost time

1. The tracker **stops advertising** after roughly fifteen to twenty connect and abort cycles.
   A tap or movement brings it back. Batch work into one session, which is why sweep mode exists.
2. After a host drops the link, the tracker takes **about 30 seconds** to re-advertise.
3. The macOS peripheral UUID **rotates**; the advertised `id=` field is the stable identity.
4. The tracker chooses its **PSK identity** per peer state. Measured: one failed mobile
   data handshake (wrong key under the offered key id) demotes that peer to `BOOTSTRAP`,
   and the demotion held across several successful bootstrap sessions and minutes. Do not
   test a wrong key against a live binding. Recovery is `docs/9` item 8.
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
| treadmill HUD consumer | `~/merach-t19-bridge/hud`, shows live bpm and heart rate zones |

Scheduled check: the current mobile data key's expiry suffix decodes to 2027-02-02T16:56:58Z.
On that date connect the Mac and see whether the tracker still offers the same identity and
accepts the handshake (docs/9 item 7).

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
| full CoAP surface | done: `t=primary` and `t=sc` measured 4.02 on this firmware, `docs/17` |
| archive plaintext | optional: a key candidate scores a hit in `try_dump_key.py` |
