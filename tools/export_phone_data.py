#!/usr/bin/env python3
"""Export the health data the Google Health app stores on the phone.

The app never decrypts the tracker's stored archive on the phone (see
docs/11-crypto-notes.md). The decoded data reaches the phone only as a backend
reply, and the app keeps it in a Room database:

    /data/data/com.fitbit.FitbitMobile/databases/accounts/<n>/cca-storage

This tool reads that SQLite file and writes JSON. It never talks to a tracker,
never needs the tracker key, and works on a pulled copy of the database.

Pull a copy from a rooted phone with adb, as root:

    adb root
    adb shell "cd /data/data/com.fitbit.FitbitMobile && tar -cf - databases/accounts" > app.tar
    tar -xf app.tar

Then:

    python3 tools/export_phone_data.py --db databases/accounts/2/cca-storage --out export.json

Exports contain health data. Keep them out of git. The repo's .gitignore already
excludes local/.
"""

import argparse
import json
import sqlite3
import struct
import sys
from datetime import date, datetime, timedelta, timezone

# Storage type ids from the app's data core. Measured against the decompiled
# converter (defpackage/ayvi.java in a 5.14.1 jadx dump) and confirmed against
# real rows on a device that held sleep, heart rate and step data.
TYPE_NAMES = {
    1: "STEPS",
    2: "HEART_RATE",
    3: "DISTANCE",
    4: "CALORIES_EXPENDED",
    5: "FLOORS",
    6: "ACTIVE_ZONE_MINUTES",
    7: "ACTIVE_MINUTES",
    8: "ALTITUDE_GAIN",
    9: "RUN_VO2_MAX",
    11: "GROUND_CONTACT_BALANCE_PERCENTAGE",
    12: "GROUND_CONTACT_TIME",
    13: "STRIDE_LENGTH",
    14: "RUNNING_VERTICAL_OSCILLATION",
    15: "RUNNING_VERTICAL_RATIO",
    16: "GPS_LOCATION",
    17: "BLOOD_GLUCOSE",
    18: "SPEED",
    19: "RESPIRATORY_RATE",
    21: "OXYGEN_SATURATION",
    22: "RESTING_HEART_RATE",
    23: "STEP_CADENCE",
    24: "HEART_RATE_VARIABILITY",
    25: "ENVIRONMENT_MAGNET_EXISTS",
    26: "BODY_TEMPERATURE",
    27: "SEDENTARY_PERIOD_MILLIS",
    28: "CARDIO_LOAD",
    29: "SENSOR_COMPRESSION_TOKEN",
    30: "PPG_FOUNDATION_COLLECTION",
    31: "DAILY_READINESS",
    32: "CARDIO_LOAD_OBSERVED_INTERVAL",
    33: "CARDIO_ACUTE_CHRONIC_WORKLOAD_RATIO",
    34: "DAILY_OXYGEN_SATURATION",
    35: "DAILY_HEART_RATE_VARIABILITY",
    36: "DAILY_TIME_IN_HEART_RATE_ZONES",
    37: "DAILY_SLEEP_TEMPERATURE_DERIVATIONS",
    38: "RESTING_HEART_RATE_PERSONAL_RANGE",
    39: "SLEEP",
    40: "EXERCISE",
    41: "HEART_RATE_ROLLUP",
    42: "HOURLY_ACTIVITY",
    43: "HEART_RATE_NOTIFICATION",
    44: "DEMOGRAPHIC_VO2_MAX",
    45: "HEART_RATE_VARIABILITY_PERSONAL_RANGE",
    46: "SLEEP_NEED",
    47: "SLEEP_PERIOD",
    48: "PPG_FOUNDATION_BATCH",
    49: "WEIGHT",
    50: "OXYGEN_SATURATION_PERSONAL_RANGE",
    51: "RESPIRATORY_RATE_PERSONAL_RANGE",
    52: "SKIN_TEMPERATURE_PERSONAL_RANGE",
    53: "BASAL_BODY_TEMPERATURE",
    54: "SKIN_TEMPERATURE",
    55: "BODY_FAT_PERCENTAGE",
    56: "MENSTRUAL_PERIOD",
    57: "MENSTRUAL_FLOW",
    58: "OVULATION_TEST",
    59: "SEXUAL_ACTIVITY",
    60: "CERVICAL_MUCUS_QUALITY",
    61: "WHEELCHAIR_PUSHES",
    62: "NUTRITION_LOG",
    63: "HYDRATION_LOG",
    64: "DAILY_SLEEP_TEMPERATURE_DERIVATIONS_PERSONAL_RANGE",
    65: "TIME_IN_HEART_RATE_ZONE",
    66: "ACTIVE_ENERGY_BURNED",
    67: "DAILY_HEART_RATE_ZONES",
    68: "POWER",
    69: "BASAL_METABOLIC_RATE",
    70: "MINDFULNESS_SESSION",
    81: "STRESS_SCORE",
    84: "BLOOD_PRESSURE",
    85: "DAILY_SLEEP_BREATHING_QUALITY",
}

# Sleep stage ids, from the decompiled enum SLEEP_STAGE_TYPE_* (defpackage/byel.java).
STAGE_NAMES = {
    0: "UNSPECIFIED",
    1: "AWAKE",
    2: "LIGHT",
    3: "DEEP",
    4: "REM",
    5: "ASLEEP",
    6: "RESTLESS",
}

EPOCH = date(1970, 1, 1)


def local_date(day_number):
    """A localDate column is days since 1970-01-01."""
    if day_number is None:
        return None
    return (EPOCH + timedelta(days=day_number)).isoformat()


def iso_from_us(micros, offset_seconds=0):
    if not micros:
        return None
    tz = timezone(timedelta(seconds=offset_seconds or 0))
    return datetime.fromtimestamp(micros / 1_000_000, tz).isoformat()


def read_varint(buf, i):
    value = 0
    shift = 0
    while True:
        b = buf[i]
        i += 1
        value |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return value, i


def parse_wire(buf):
    """Decode a protobuf message into a list of (field, kind, value) tuples."""
    fields = []
    i = 0
    while i < len(buf):
        tag, i = read_varint(buf, i)
        field, wire = tag >> 3, tag & 7
        if wire == 0:
            value, i = read_varint(buf, i)
            fields.append((field, "varint", value))
        elif wire == 1:
            fields.append((field, "fixed64", struct.unpack("<Q", buf[i:i + 8])[0]))
            i += 8
        elif wire == 2:
            length, i = read_varint(buf, i)
            fields.append((field, "bytes", buf[i:i + length]))
            i += length
        elif wire == 5:
            fields.append((field, "fixed32", struct.unpack("<I", buf[i:i + 4])[0]))
            i += 4
        else:
            raise ValueError(f"unsupported wire type {wire}")
    return fields


def wire_to_json(buf, depth=0):
    """Best effort JSON view of a protobuf payload."""
    if depth > 8:
        return f"<{len(buf)} bytes>"
    try:
        fields = parse_wire(buf)
    except (ValueError, IndexError, struct.error):
        return buf.hex()
    out = []
    for field, kind, value in fields:
        if kind == "bytes":
            entry = {"field": field}
            text = None
            try:
                text = value.decode("utf-8")
                if not text.isprintable():
                    text = None
            except UnicodeDecodeError:
                pass
            if text is not None:
                entry["text"] = text
            else:
                entry["msg"] = wire_to_json(value, depth + 1)
            out.append(entry)
        else:
            out.append({"field": field, kind: value})
    return out


def timestamp_msg(value):
    """A nested message that holds {1: epochSeconds}."""
    if isinstance(value, bytes):
        try:
            for field, kind, inner in parse_wire(value):
                if field == 1 and kind == "varint":
                    return inner
        except (ValueError, IndexError):
            pass
    return None


def session_body(payload):
    """Session rows carry a 2 byte header: the storage type id, then zero."""
    if len(payload) >= 2 and payload[1] == 0 and payload[0] in TYPE_NAMES:
        return payload[2:]
    return payload


def decode_sleep(payload):
    """Decode a SLEEP session payload: a stage timeline plus a minute summary."""
    out = {"stages": [], "wakeSegments": []}
    summary = {}
    for field, kind, value in parse_wire(session_body(payload)):
        if field == 1 and kind == "varint":
            out["sleepType"] = {1: "CLASSIC", 2: "STAGES"}.get(value, value)
        elif field == 2 and kind == "bytes":
            segment = {}
            for f2, k2, v2 in parse_wire(value):
                if f2 == 1 and k2 == "varint":
                    segment["stage"] = STAGE_NAMES.get(v2, v2)
                elif f2 == 2 and k2 == "bytes":
                    for f3, k3, v3 in parse_wire(v2):
                        start = end = None
                        if f3 == 1 and k3 == "bytes":
                            start = timestamp_msg(v3)
                        elif f3 == 3 and k3 == "bytes":
                            end = timestamp_msg(v3)
                        if start:
                            segment["startEpoch"] = start
                        if end:
                            segment["endEpoch"] = end
            if segment:
                out["stages"].append(segment)
        elif field == 6 and kind == "bytes":
            for f6, k6, v6 in parse_wire(value):
                if f6 == 3 and k6 == "varint":
                    summary["asleepMinutes"] = v6
                elif f6 == 4 and k6 == "varint":
                    summary["awakeMinutes"] = v6
                elif f6 == 5 and k6 == "bytes":
                    stage = minutes = None
                    for f7, k7, v7 in parse_wire(v6):
                        if f7 == 1 and k7 == "varint":
                            stage = STAGE_NAMES.get(v7, v7)
                        elif f7 == 2 and k7 == "varint":
                            minutes = v7
                    if stage is not None:
                        summary.setdefault("stageMinutes", {})[stage] = minutes
        elif field == 9 and kind == "bytes":
            wake = {}
            for f9, k9, v9 in parse_wire(value):
                start = end = None
                if f9 == 1 and k9 == "bytes":
                    start = timestamp_msg(v9)
                elif f9 == 3 and k9 == "bytes":
                    end = timestamp_msg(v9)
                if start:
                    wake["startEpoch"] = start
                if end:
                    wake["endEpoch"] = end
            if wake:
                out["wakeSegments"].append(wake)
    if summary:
        out["summary"] = summary
    return out


def decode_sleep_period(payload):
    """Decode a SLEEP_PERIOD payload: bedtime, wake time and date fields."""
    out = {}
    for field, kind, value in parse_wire(session_body(payload)):
        if field == 11 and kind == "bytes":
            parts = [v for f, k, v in parse_wire(value) if k == "varint"]
            if len(parts) >= 3:
                out["date"] = f"{parts[0]:04d}-{parts[1]:02d}-{parts[2]:02d}"
        elif field == 12 and kind == "bytes":
            parts = [v for f, k, v in parse_wire(value) if k == "varint"]
            if len(parts) >= 6:
                out["bedtimeLocal"] = "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}".format(*parts[:6])
        elif field == 13 and kind == "bytes":
            parts = [v for f, k, v in parse_wire(value) if k == "varint"]
            if len(parts) >= 6:
                out["wakeTimeLocal"] = "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}".format(*parts[:6])
        elif field == 14 and kind == "bytes":
            out["reference"] = value.decode("utf-8", "replace")
    return out


def decode_exercise(payload):
    """Decode an EXERCISE payload far enough to name the activity."""
    out = {}
    for field, kind, value in parse_wire(session_body(payload)):
        if field == 2 and kind == "bytes":
            out["activity"] = value.decode("utf-8", "replace")
        elif field == 3 and kind == "bytes":
            out["name"] = value.decode("utf-8", "replace")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", required=True, help="path to the cca-storage SQLite file")
    parser.add_argument("--out", help="output JSON path (default stdout)")
    parser.add_argument("--no-raw", action="store_true",
                        help="omit the raw decoded protobuf tree for session payloads")
    args = parser.parse_args()

    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    export = {
        "source": "cca-storage",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "sessions": [],
        "timeSeries": [],
        "daily": [],
    }

    type_label = lambda t: TYPE_NAMES.get(t, f"TYPE_{t}")

    rows = db.execute(
        "select type, id, startTime, endTimeExclusive, startTimeOffset, endTimeOffset,"
        "       startDate, endDate, payload, created, lastModified,"
        "       source_manualEntry, source_firstParty"
        "  from Sessions order by startTime"
    ).fetchall()
    for row in rows:
        tname = type_label(row["type"])
        entry = {
            "type": tname,
            "id": str(row["id"]),
            "start": iso_from_us(row["startTime"], row["startTimeOffset"]),
            "end": iso_from_us(row["endTimeExclusive"], row["endTimeOffset"]),
            "startEpochSeconds": (row["startTime"] or 0) // 1_000_000 or None,
            "endEpochSeconds": (row["endTimeExclusive"] or 0) // 1_000_000 or None,
            "startLocalDate": local_date(row["startDate"]),
            "endLocalDate": local_date(row["endDate"]),
            "manualEntry": bool(row["source_manualEntry"]),
        }
        payload = row["payload"] or b""
        if row["type"] == 39:
            entry["sleep"] = decode_sleep(payload)
        elif row["type"] == 47:
            entry["sleepPeriod"] = decode_sleep_period(payload)
        elif row["type"] == 40:
            entry["exercise"] = decode_exercise(payload)
        if not args.no_raw:
            entry["payload"] = wire_to_json(session_body(payload))
        export["sessions"].append(entry)

    rows = db.execute(
        "select type, startTime, endTime, startOffset, endOffset,"
        "       double1, double2, double3, int1, int2, int3"
        "  from TimeSeriesDataPoints order by startTime"
    ).fetchall()
    for row in rows:
        sample = {
            "type": type_label(row["type"]),
            "start": iso_from_us(row["startTime"], row["startOffset"]),
            "end": iso_from_us(row["endTime"], row["endOffset"]),
        }
        for column in ("double1", "double2", "double3", "int1", "int2", "int3"):
            if row[column] is not None:
                sample[column] = row[column]
        export["timeSeries"].append(sample)

    rows = db.execute(
        "select type, localDate, double1, double2, double3, int1, int2, int3"
        "  from CivilDayDataPoints order by localDate, type"
    ).fetchall()
    for row in rows:
        entry = {"date": local_date(row["localDate"]), "type": type_label(row["type"])}
        for column in ("double1", "double2", "double3", "int1", "int2", "int3"):
            if row[column] is not None:
                entry[column] = row[column]
        export["daily"].append(entry)

    text = json.dumps(export, indent=2)
    if args.out:
        with open(args.out, "w") as handle:
            handle.write(text + "\n")
        counts = {
            "sessions": len(export["sessions"]),
            "timeSeries": len(export["timeSeries"]),
            "daily": len(export["daily"]),
        }
        print(f"wrote {args.out}: {counts}")
    else:
        print(text)


if __name__ == "__main__":
    try:
        main()
    except sqlite3.Error as error:
        sys.exit(f"error: {error}")
