# 16. Where the decoded data actually lives: the phone's cca-storage

The tracker never hands over history in the clear. The archive dump is encrypted a
second time inside the DTLS envelope ([11-crypto-notes.md](11-crypto-notes.md)), and the
app uploads it without decrypting ([8-app-internals.md](8-app-internals.md)). The plaintext
reaches the phone only one way: the backend decodes the dump and replies, and the app
stores the reply in a plain SQLite database.

That database is the practical answer to "where is my sleep data". It needs a rooted
phone, not the tracker, and not the envelope key.

**Confidence: measured**, on a Pixel 2 XL running Google Health 5.14.1 with an Inspire 3
paired and syncing, except where marked.

## Files on the phone

Measured under `/data/data/com.fitbit.FitbitMobile/`, owned by the app uid, readable as
root:

| Path | What it is |
|---|---|
| `databases/accounts/<n>/cca-storage` | the decoded store: sessions, time series, daily rollups. 1.8 MB plus a 524 KB WAL here |
| `databases/health-metrics-database` | weight metrics; heart rate tables sat empty until a WAL checkpoint |
| `databases/goals-database` | 180 `GoalRecordEntity` rows |
| `files/cardio_load_database` | 31 cardio load buckets plus calibration |
| `files/enhanced_readiness_database` | readiness calibration |
| `cache/sync-<ts>.bin` | **not plaintext**. These are the tracker's encrypted dumps, cached before upload, same `03 04 00 00 02` envelope as the wire. See [11-crypto-notes.md](11-crypto-notes.md) |

The name says "Health Connect", and the schema is Health Connect shaped: sessions,
time series data points, civil day data points. The app keeps its own decoded copy here,
in addition to anything Health Connect itself exports.

## Schema

From the file itself (`sqlite3 .schema`), **measured**:

```sql
TimeSeriesDataPoints(type, source, startTime, endTime,
    sourceApplicationPackageName, sourceApplicationWebClientId, sourceDeviceType,
    sourcePlatform, sourceRecordingMethod, startOffset, endOffset,
    serializedValue, double1..double6, int1..int3,
    PRIMARY KEY(type, source, startTime, endTime))

CivilDayDataPoints(type, source, localDate, serializedValue,
    double1..double6, int1..int3)

Sessions(type, id, startTime, endTimeExclusive, startTimeOffset, endTimeOffset,
    startDate, endDate, source, payload, created, lastModified,
    source_applicationPackageName, source_deviceId,
    source_manualEntry, source_firstParty)
```

Column conventions, all **measured**:

| Column | Meaning |
|---|---|
| `startTime`, `endTime` | epoch microseconds |
| `startOffset`, `endTimeOffset` | zone offset in seconds (`-28800` for Pacific time) |
| `localDate`, `startDate`, `endDate` | days since 1970-01-01 (`20811` is 2026-12-24) |
| `source` | a blob holding the tracker's id bytes |
| `payload` | a session protobuf with a 2 byte header |

## The type id map

The `type` integers in every table are one numbering, recovered from the decompiled
converter (`defpackage/ayvi.java` switch on the `awez` enum) and confirmed against real
rows: the row with type 39 holds sleep stages, type 41 holds per minute heart rate
min/avg/max. **Confidence: code plus measured for the types seen on a real device.** A
second enum (`bvyx.java`) numbers things differently (sleep 45 there); it is not what this
database uses.

| Id | Type | Id | Type |
|---|---|---|---|
| 1 | STEPS | 42 | HOURLY_ACTIVITY |
| 2 | HEART_RATE | 43 | HEART_RATE_NOTIFICATION |
| 3 | DISTANCE | 44 | DEMOGRAPHIC_VO2_MAX |
| 4 | CALORIES_EXPENDED | 45 | HEART_RATE_VARIABILITY_PERSONAL_RANGE |
| 5 | FLOORS | 46 | SLEEP_NEED |
| 6 | ACTIVE_ZONE_MINUTES | 47 | SLEEP_PERIOD |
| 7 | ACTIVE_MINUTES | 48 | PPG_FOUNDATION_BATCH |
| 8 | ALTITUDE_GAIN | 49 | WEIGHT |
| 9 | RUN_VO2_MAX | 50 | OXYGEN_SATURATION_PERSONAL_RANGE |
| 11 | GROUND_CONTACT_BALANCE_PERCENTAGE | 51 | RESPIRATORY_RATE_PERSONAL_RANGE |
| 12 | GROUND_CONTACT_TIME | 52 | SKIN_TEMPERATURE_PERSONAL_RANGE |
| 13 | STRIDE_LENGTH | 53 | BASAL_BODY_TEMPERATURE |
| 14 | RUNNING_VERTICAL_OSCILLATION | 54 | SKIN_TEMPERATURE |
| 15 | RUNNING_VERTICAL_RATIO | 55 | BODY_FAT_PERCENTAGE |
| 16 | GPS_LOCATION | 56 | MENSTRUAL_PERIOD |
| 17 | BLOOD_GLUCOSE | 57 | MENSTRUAL_FLOW |
| 18 | SPEED | 58 | OVULATION_TEST |
| 19 | RESPIRATORY_RATE | 59 | SEXUAL_ACTIVITY |
| 21 | OXYGEN_SATURATION | 60 | CERVICAL_MUCUS_QUALITY |
| 22 | RESTING_HEART_RATE | 61 | WHEELCHAIR_PUSHES |
| 23 | STEP_CADENCE | 62 | NUTRITION_LOG |
| 24 | HEART_RATE_VARIABILITY | 63 | HYDRATION_LOG |
| 26 | BODY_TEMPERATURE | 64 | DAILY_SLEEP_TEMP_DERIVATIONS_PERSONAL_RANGE |
| 27 | SEDENTARY_PERIOD_MILLIS | 65 | TIME_IN_HEART_RATE_ZONE |
| 28 | CARDIO_LOAD | 66 | ACTIVE_ENERGY_BURNED |
| 29 | SENSOR_COMPRESSION_TOKEN | 67 | DAILY_HEART_RATE_ZONES |
| 30 | PPG_FOUNDATION_COLLECTION | 68 | POWER |
| 31 | DAILY_READINESS | 69 | BASAL_METABOLIC_RATE |
| 33 | CARDIO_ACUTE_CHRONIC_WORKLOAD_RATIO | 70 | MINDFULNESS_SESSION |
| 34 | DAILY_OXYGEN_SATURATION | 81 | STRESS_SCORE |
| 35 | DAILY_HEART_RATE_VARIABILITY | 84 | BLOOD_PRESSURE |
| 36 | DAILY_TIME_IN_HEART_RATE_ZONES | 85 | DAILY_SLEEP_BREATHING_QUALITY |
| 37 | DAILY_SLEEP_TEMPERATURE_DERIVATIONS | | |
| 38 | RESTING_HEART_RATE_PERSONAL_RANGE | | |
| 39 | SLEEP | | |
| 40 | EXERCISE | | |
| 41 | HEART_RATE_ROLLUP | | |

## What a week of data looked like

**Measured**, one Inspire 3, one account, after a week of wear:

| Table | Types present | Rows |
|---|---|---|
| `TimeSeriesDataPoints` | STEPS (923, 1 min buckets in `int1`), HEART_RATE_ROLLUP (921, `double1` avg / `double2` min / `double3` max per minute), HEART_RATE (369, per beat samples in `double1`, recorded during live sessions only) | 2213 |
| `CivilDayDataPoints` | STEPS, DISTANCE, CALORIES_EXPENDED, ACTIVE_ZONE_MINUTES, RESTING_HEART_RATE, RESPIRATORY_RATE, DAILY_READINESS, DAILY_OXYGEN_SATURATION, DAILY_HEART_RATE_VARIABILITY, DAILY_SLEEP_TEMPERATURE_DERIVATIONS, CARDIO_LOAD, CARDIO_ACUTE_CHRONIC_WORKLOAD_RATIO, STRESS_SCORE, personal ranges, ACTIVE_ENERGY_BURNED, DAILY_HEART_RATE_ZONES | 129 |
| `Sessions` | SLEEP (10 nights), SLEEP_PERIOD (10), EXERCISE (5 walks) | 25 |

Sleep is there in full: per stage start and end times, minute summaries, and a separate
SLEEP_PERIOD row with bedtime and wake time to the second.

## Session payload format

`Sessions.payload` starts with a 2 byte header: the storage type id, then a zero byte
(`27 00` for type 39, `2f 00` for 47, `28 00` for 40). The rest is protobuf.
**Confidence: measured** for the shapes below; field names marked likely are inferred from
values, not from server code.

**Type 39, SLEEP.** The payload a sleep stage export needs:

| Field | Content |
|---|---|
| 1 | sleep style: 1 classic, 2 stages (**code**; value 2 measured) |
| 2, repeated | a stage segment: `1` stage enum (1 awake, 2 light, 3 deep, 4 rem), `2` interval with `1` start message holding epoch seconds, `3` end message holding epoch seconds |
| 6 | summary: `3` minutes asleep, `4` minutes awake, `5` repeated stage minutes (**likely**; the sums matched the stage timeline exactly: 409 asleep plus 40 awake equals 449 minutes in bed) |
| 9, repeated | wake segments during sleep, same interval shape |

On one real night the stage timeline held 31 segments, the summary's stage minutes summed
exactly to the asleep plus awake total, and the segments covered the full session window.

**Type 47, SLEEP_PERIOD.** Start and end messages in fields 1 and 3, a date message in
field 11, a bedtime message in field 12, a wake time message in field 13, and a
`sleeps/<id>` reference in field 14. Measured: the bedtime and wake fields carried the
local time to the second, and the date field matched the session's end date.

**Type 40, EXERCISE.** Field 2 activity name (`WALKING`), field 3 display name
(`Walk`), further nested detail fields not yet mapped.

## Exporter

`tools/export_phone_data.py` reads the database and writes JSON with sessions (sleep
decoded to a stage timeline), time series and daily rows. It runs on a pulled copy, needs
no tracker and no key:

```
adb root
adb shell "cd /data/data/com.fitbit.FitbitMobile && tar -cf - databases/accounts" > app.tar
tar -xf app.tar
python3 tools/export_phone_data.py --db databases/accounts/2/cca-storage --out export.json
```

Exports are health data. Keep them out of git; `local/` is ignored on both sides of this
project.

## What this closes, and what it does not

| Question | Answer |
|---|---|
| Where is my sleep data, decoded | the phone's `cca-storage`, sessions type 39 |
| Where are steps, heart rate, readiness, stress | the same file, tables above |
| Can the tracker's encrypted dump be read directly | no key published; see [11-crypto-notes.md](11-crypto-notes.md) |
| Live data without the phone | solved, `GET /liveactivity` on the Mac; see the dashboard work |
| Fresh history without the phone | needs a sync with the phone present, then this database |

The one thing this store cannot do is produce fresh data with the phone off the network.
It holds what the last sync decoded.

## How to check any claim on this page

```
sqlite3 cca-storage ".schema"
sqlite3 cca-storage "select type, count(*) from Sessions group by type"
sqlite3 cca-storage "select hex(substr(payload,1,2)), type from Sessions limit 5"
python3 tools/export_phone_data.py --db cca-storage --no-raw | head -50
```

And in a jadx dump of the app, the type map lands in `defpackage/ayvi.java`, the sleep
stage parse in `defpackage/ayfs.java`, and the session table list in
`com/google/android/libraries/fitbit/data/core/storage/api/sessions/` plus
`StorageRoomDatabase_Impl.java`.
