# 9. Open questions

Each item states what is unknown, why it matters, and what evidence would settle it. Items
that public work has since closed are marked, with a link to
[10-prior-art.md](10-prior-art.md).

## 1. Does key provisioning require a passing attestation?

**Narrowed: the attestation in the pairing flow is the tracker's, not the phone's.**

**Code, 5.14.1.** The tracker pairing flow (`...pairingflow.anari`) asks the tracker for an
attestation blob with `GET pair/attestation/request` (`agpp.java:84`), posts those bytes to
`POST v1/devices/attest` (`agqj.java`, `agqi.java`), and forwards the backend reply with
`POST pair/attestation/response` (`agpp.java:261`). The request body is raw bytes (`cdkd`),
so the payload is produced by the tracker and the phone is only a relay. No Play Integrity
call sits in this path. The `Build.TAGS` check in the app is in an unrelated cache
configuration (`odh.java:5719`).

**Measured on this phone.** A rooted Pixel 2 XL on LineageOS 22.2 with an unlocked
bootloader and uncertified Play Protect signed in, received both device keys in its store,
and synced. The tracker was already on the account, so the fresh pairing register step did
not run here.

**Still open.** A brand new tracker paired on a rooted phone. That test would need a second
tracker or giving up the existing bond, so it was not run. The phone side is not the gate.

## 2. Is the key provisioned at pairing time or at first encrypted session?

**Closed: on demand during the first sync, from the backend device record.**

**Code, 5.14.1.** `qjk.java` (case 6, run via `rur.j`) reads the cached
`user/-/devices/device/<id>` JSON: `keys.primaryKey` and `keys.secondaryKey`, each a base64
key plus a numeric key id. It writes both into the BKS store by key id and stores the file.
`qkj.java` calls `rur.j(deviceId)` when a `MobileDataError` reports a missing key, then
retries the sync. So provisioning is triggered by the sync path, not by the BLE pairing
step.

**Measured.** The keystore file was written 0.28 seconds after the first sync cache file,
and the account data file appeared 50 seconds earlier. It was never rewritten during any
later sync. The store holds exactly two entries, the primary and secondary key from the
device record. Pairing and first sync happened in the same minute on this phone, but the
code path is sync-triggered.

## 3. What is the `4EEE1C00` service for?

**Narrowed: not used by the Google Health app, not part of the data path.**

**Code.** Every `UUID.fromString` literal in the 5.14.1 app was enumerated. The app knows
`FD62`, `ABBAFF00`, `ABBAFC00`, `ABBAFD00`, `AC2F0045` and the standard services. It has no
reference to `4EEE1C00` or any of its seven characteristics.

**Measurement.** No traffic on the service during an Android sync capture
([8-app-internals.md](8-app-internals.md)). A public web search found only a forum post
listing the UUID among proprietary Fitbit services, with no identification of its function.
The most likely explanation is a firmware internal or legacy channel. Treat it as unused
and do not build on it.

## 4. What is `AC2F0045` for?

**Closed: the GoldenGate GATT database cache / confirmation service.**

**Code, 5.14.1.** `GattCacheService` (server) and `GattDatabaseConfirmationService` (client)
both use `AC2F0045-8182-4BE5-91E0-2992E6B40EBB`. The server adds an
`EphemeralCharacteristicPointer` (`AC2F0145`, read) and an `EphemeralCharacteristic`
(`AC2F0345`, write and notify). The macOS transport reads the pointer on connect, then
fetches the ephemeral value pages. This is the standard GATT database hash/confirmation
pattern: a bonded peer confirms the peer's GATT layout without a full service discovery. On
the tracker, `AC2F0145` is the pointer and `AC2F2745` is the ephemeral value. It carries no
health data.

## 5. Does the tracker accept a second bonded central?

**Closed: yes.** Measured on this device. A Mac with the full open source stack connected, the
tracker completed GattLink and opened DTLS toward the Mac. airLocal went further and completed
the whole bonding sequence, including `PUT /bond/control` with `08 78` and verified link
encryption, then read `/liveactivity` with the phone switched off. See
[6-what-we-tried.md](6-what-we-tried.md) item 5b and
[10-prior-art.md](10-prior-art.md).

The remaining limit is that the tracker accepts only one Golden Gate owner at a time, so the
app and a local client must take turns.

## 6. Can the 215 byte MTU limit be raised?

**Closed: the 247 ATT MTU cap is in the tracker firmware.**

**Measured.** The phone asks for 527 and the tracker grants 247. The Mac asks through
CoreBluetooth and gets `maximumWriteValueLengthForType:` = 244 bytes of payload, which is
ATT MTU 247, matching the tracker's own link status value. Two centrals with different
requests, same answer. The stack IP MTU is 1280, so the limit is the ATT layer.

## 7. How long does an expiry give?

**Open. The suffix is advisory to the client; enforcement is tracker-side and untested.**

**Measured.** The expiry field is 8 hex characters, seconds since 1970. One observed value
sat about a year out, and the tracker offered the same key id and expiry across an iOS
capture and a Mac run weeks apart. The Mac resolver matches the identity by key id only and
ignores the expiry suffix, so an expired suffix still resolves locally if the key is in the
store.

**Code.** The device record supplies primary and secondary keys with numeric ids, no expiry
field. The tracker generates the identity suffix. Nothing in the phone app checks it either.

**What would settle it.** Wait for the expiry instant, or set the tracker clock past it. The
second is a state change on the live tracker and was not risked.

**Scheduled test.** The current binding's expiry suffix decodes to 2027-02-02T16:56:58Z.
On that date, connect the Mac and check whether the tracker still offers the same
`MD-<key id>-<expiry>` identity and whether the handshake and `/sync/status` still work.
If the offer changes to `BOOTSTRAP` or the handshake fails, the tracker enforces the suffix
and the Mac will need a fresh sync from the phone to provision a new key.

## 8. Does the bootstrap session carry the key in any encoded form?

**Closed, with a twist.** Measured on this device. DTLS completes with the **public** bootstrap
key. Live resources return `4.01`, but `GET /sync/dump` returns `2.05` with 33 to 39 KB of
stored data. So bootstrap authorizes the encrypted archive and nothing live. Map and dump
layout in [12-bootstrap-session.md](12-bootstrap-session.md).

**Follow-up: what makes the tracker offer `BOOTSTRAP` instead of `MD-<key id>-<expiry>`?**

**Measured: a failed mobile data handshake demotes that peer to bootstrap.** One connect
answered the offered `MD-` key id with a wrong 16 byte key. The next connect from the same
Mac was offered `BOOTSTRAP`. Answering `BOOTSTRAP` with the public key opened a session
(only `/sync/dump` allowed, `4.01` on `/sync/status`). The tracker kept offering `BOOTSTRAP`
across several successful bootstrap sessions and several minutes; it did not revert on its
own in that window.

**Recovery measured.** The demotion is not permanent. A sync from another bonded host
resets it: the paired iPhone ran a Google Health sync, its Bluetooth was turned off, the
tracker was tapped to wake, and the next Mac connect was offered `MD-<key id>-<expiry>`
again, with DTLS verified and `/sync/status` answering. The phone or iPhone sync is the
restore path. A tracker restart is untested but likely works the same way. Operational
rule: do not test a wrong key against a live binding, because it demotes the peer until
another host syncs or the tracker restarts.

**Code.** `StackPeer.java:863` checks the PSK identity after the handshake. For `BOOTSTRAP`
and `hello` it does not install the CoAP `GROUP_0` filter, which matches the measured split:
only the dump is reachable over bootstrap.

## 9. New: can the historical dump envelope be opened without the backend?

**It matters for the ciphertext itself only.** It is the difference between live local data
and a full local archive.

**Evidence that exists.** A 21 byte prefix, a body length that is always a multiple of 16, and
no decryption with the transport key. Analysis in [11-crypto-notes.md](11-crypto-notes.md).

**Key store candidate closed.** The rooted phone's BKS store holds exactly two entries, the
primary and secondary device keys from the device record. Both were tested with
`tools/try_dump_key.py` against the plain dump, the `t=app`, `t=pair`, `t=configSync` and
`t=dksync` dumps, in ECB, CBC and CTR modes. No hit on any body. The envelope key is not in
the app's key store.

**Remaining candidates.** The tracker firmware image, or a decoded backend reply caught in
the app. The app never decrypts the archive itself, so a hook on the app yields ciphertext
unless it catches a decoded response.

**Largely closed for the practical case.** Measured: the decoded plaintext already sits in the
app's `cca-storage` SQLite database, no hook needed. Sleep with per stage times, heart rate
rollups, steps and daily scores, exported by one tool. See [16-phone-data-store.md](16-phone-data-store.md).

## 10. Why does `sync/dump?t=primary` return 4.02?

**Closed: the option value is refused on this firmware.** Measured. The reader was changed
to send multiple query options, and `t=primary` and `t=sc` still returned 4.02 with the same
26 byte error body, across seven `event=` labels (with and without the app's `req=<uuid>`
option). The controls worked: `t=app` and `t=dksync` returned dumps with the same extra
options attached. The app treats 4.00 and 4.01 as a cue to retry plain `/sync/dump`, not
4.02, so it would see the same refusal. Likely these dump classes are not implemented on
the Inspire 3 firmware. Full table in [17-coap-surface.md](17-coap-surface.md).

**What would still settle the error number.** A name for GoldenGate error 246 in firmware
strings, or a second product where `t=primary` succeeds. A search of the app for a matching
enum name found nothing; the error body is produced by the tracker.

## How to record an answer

When one of these gets resolved, put the measurement in the doc that covers the area, add the
number to the tables, and add a line to [6-what-we-tried.md](6-what-we-tried.md) if the result
is a dead end. Do not replace an open item with a guess.
