"""Download Garmin running activities and rebuild the Garmin staging files.

Raw zone, in data/raw/garmin/:
- activities/{id}.json (activity list entry), activity_details/{id}.json (get_activity)
- fit/{id}.fit, profile/heart_rate_zones.json
Staging zone, in data/staging/: garmin_activities, garmin_track_points, garmin_laps,
garmin_splits and garmin_hr_zones, as parquet files.
Only whitelisted fields reach staging. Positions, place names, account fields,
the FIT user_profile messages and body battery are never read.
The API key and the bearer token are handled by the package only. They are never printed.
"""

import io
import json
import time
import zipfile
from datetime import date
from pathlib import Path

import fitdecode
import pandas as pd
from garmin_personal_api import (
    GarminPersonalApiClient,
    HttpError,
    PersonalApiAuthenticator,
    resolve_api_key,
)

from running import RAW, STAGING

RAW_GARMIN = RAW / "garmin"
RAW_JSON = RAW_GARMIN / "activities"
RAW_DETAILS = RAW_GARMIN / "activity_details"
RAW_FIT = RAW_GARMIN / "fit"
RAW_PROFILE = RAW_GARMIN / "profile"

START_DATE = "2026-08-13"
PAGE_SIZE = 100
PAUSE_S = 1
RETRY_WAITS_S = [2, 4, 8]

# Fields kept from the activity list entry.
ACTIVITY_FIELDS = [
    "activityId", "startTimeGMT", "distance", "duration", "elapsedDuration", "movingDuration",
    "elevationGain", "elevationLoss", "averageHR", "maxHR", "averageSpeed", "avgGradeAdjustedSpeed",
    "averageRunningCadenceInStepsPerMinute", "maxRunningCadenceInStepsPerMinute",
    "avgStrideLength", "avgGroundContactTime", "avgVerticalOscillation", "avgVerticalRatio",
    "avgPower", "maxPower", "normPower", "calories", "steps",
    "aerobicTrainingEffect", "anaerobicTrainingEffect", "trainingEffectLabel", "vO2MaxValue", "lapCount",
    "hrTimeInZone_1", "hrTimeInZone_2", "hrTimeInZone_3", "hrTimeInZone_4", "hrTimeInZone_5",
    "powerTimeInZone_1", "powerTimeInZone_2", "powerTimeInZone_3", "powerTimeInZone_4", "powerTimeInZone_5",
    "fastestSplit_1000", "fastestSplit_1609", "fastestSplit_5000", "fastestSplit_10000", "fastestSplit_21098",
]  # fmt: skip
# Fields kept from summaryDTO of the details.
DETAIL_FIELDS = {"directWorkoutRpe": "rpe", "directWorkoutFeel": "feel"}
SPLIT_FIELDS = [
    "splitType", "noOfSplits", "distance", "duration", "movingDuration", "averageSpeed",
    "averageHR", "maxHR", "averagePower", "averageRunCadence", "strideLength",
    "groundContactTime", "verticalOscillation", "verticalRatio", "elevationGain", "elevationLoss",
]  # fmt: skip
ZONE_FIELDS = [
    "sport", "trainingMethod", "maxHeartRateUsed", "restingHeartRateUsed",
    "zone1Floor", "zone2Floor", "zone3Floor", "zone4Floor", "zone5Floor",
]  # fmt: skip
# FIT record fields: output column, then the FIT names tried in order.
RECORD_FIELDS = {
    "altitude_m": ("enhanced_altitude", "altitude"),
    "distance_m": ("distance",),
    "heart_rate": ("heart_rate",),
    "cadence": ("cadence",),
    "fractional_cadence": ("fractional_cadence",),
    "speed_mps": ("enhanced_speed", "speed"),
    "power_w": ("power",),
    "stance_time_ms": ("stance_time",),
    "step_length_mm": ("step_length",),
    "vertical_oscillation_mm": ("vertical_oscillation",),
    "vertical_ratio": ("vertical_ratio",),
}
LAP_FIELDS = {
    "start_time": "start_time", "elapsed_s": "total_elapsed_time", "timer_s": "total_timer_time",
    "distance_m": "total_distance", "avg_hr": "avg_heart_rate", "max_hr": "max_heart_rate",
    "avg_speed_mps": "enhanced_avg_speed", "avg_power_w": "avg_power", "avg_cadence": "avg_running_cadence",
    "ascent_m": "total_ascent", "descent_m": "total_descent", "intensity": "intensity", "trigger": "lap_trigger",
}  # fmt: skip


def with_retry(fn, *args, **kwargs):
    """Call the API and retry on HTTP 429 or 5xx with growing waits."""
    for attempt in range(len(RETRY_WAITS_S) + 1):
        try:
            return fn(*args, **kwargs)
        except HttpError as exc:
            if exc.status_code != 429 and exc.status_code < 500:
                raise
            if attempt == len(RETRY_WAITS_S):
                raise SystemExit(
                    f"Garmin API still returns HTTP {exc.status_code} after "
                    f"{len(RETRY_WAITS_S)} retries. Stopping. Try again later."
                ) from exc
            wait = RETRY_WAITS_S[attempt]
            print(f"  HTTP {exc.status_code}, retry {attempt + 1} in {wait} s")
            time.sleep(wait)


def write_atomic(path: Path, content: bytes) -> None:
    """Write to a temp file first so a crash never leaves a half file."""
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(content)
    tmp.replace(path)


def write_json(path: Path, data) -> None:
    write_atomic(path, json.dumps(data, ensure_ascii=False).encode("utf-8"))


def list_runs(client: GarminPersonalApiClient) -> list[dict]:
    """List every running activity from START_DATE to today, page by page."""
    runs, start = [], 0
    while True:
        page = with_retry(
            client.search_activities,
            start=start,
            limit=PAGE_SIZE,
            start_date=START_DATE,
            end_date=date.today(),
            activity_type="running",
        )
        page = page or []
        runs += [a for a in page if "running" in (a.get("activityType") or {}).get("typeKey", "")]
        if len(page) < PAGE_SIZE:
            return runs
        start += PAGE_SIZE


def download(client: GarminPersonalApiClient, runs: list[dict]) -> dict[str, int]:
    """Write the missing JSON, details and FIT files, then refresh the HR zones."""
    for folder in (RAW_JSON, RAW_DETAILS, RAW_FIT, RAW_PROFILE):
        folder.mkdir(parents=True, exist_ok=True)
    counts = {"json": 0, "details": 0, "fit": 0}
    calls = 0
    for run in runs:
        activity_id = run["activityId"]
        json_path = RAW_JSON / f"{activity_id}.json"
        if not json_path.exists():
            write_json(json_path, run)
            counts["json"] += 1

        details_path = RAW_DETAILS / f"{activity_id}.json"
        if not details_path.exists():
            if calls:
                time.sleep(PAUSE_S)
            write_json(details_path, with_retry(client.get_activity, activity_id))
            counts["details"] += 1
            calls += 1

        fit_path = RAW_FIT / f"{activity_id}.fit"
        if fit_path.exists():
            continue
        if calls:
            time.sleep(PAUSE_S)
        raw_zip = with_retry(client.download_activity, activity_id)
        calls += 1
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".fit")]
            if not names:
                raise SystemExit(f"No FIT file in the ZIP of activity {activity_id}")
            preferred = f"{activity_id}_ACTIVITY.fit"
            write_atomic(fit_path, zf.read(preferred if preferred in names else names[0]))
        counts["fit"] += 1

    # Zones change when the profile changes, so they are read again on each run.
    # On failure the previous file is kept.
    try:
        write_json(RAW_PROFILE / "heart_rate_zones.json", with_retry(client.get_heart_rate_zones))
    except HttpError as exc:
        print(f"  heart rate zones not refreshed: HTTP {exc.status_code}")
    return counts


def build_activities() -> pd.DataFrame:
    """One row per activity: list fields, then RPE and feel from the details."""
    rows = []
    for path in sorted(RAW_JSON.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        row = {field: raw.get(field) for field in ACTIVITY_FIELDS}
        row["typeKey"] = (raw.get("activityType") or {}).get("typeKey")
        details_path = RAW_DETAILS / path.name
        summary = {}
        if details_path.exists():
            summary = json.loads(details_path.read_text(encoding="utf-8")).get("summaryDTO") or {}
        for field, column in DETAIL_FIELDS.items():
            row[column] = summary.get(field)
        rows.append(row)
    columns = ACTIVITY_FIELDS + ["typeKey", *DETAIL_FIELDS.values()]
    return pd.DataFrame(rows, columns=columns)


def build_splits() -> pd.DataFrame:
    """splitSummaries of the details: one row per activity and split type (run, walk, stand)."""
    rows = []
    for path in sorted(RAW_DETAILS.glob("*.json")):
        details = json.loads(path.read_text(encoding="utf-8"))
        for split in details.get("splitSummaries") or []:
            rows.append({"activity_id": int(path.stem), **{f: split.get(f) for f in SPLIT_FIELDS}})
    return pd.DataFrame(rows, columns=["activity_id", *SPLIT_FIELDS])


def build_hr_zones() -> pd.DataFrame:
    path = RAW_PROFILE / "heart_rate_zones.json"
    if not path.exists():
        return pd.DataFrame(columns=ZONE_FIELDS)
    zones = json.loads(path.read_text(encoding="utf-8"))
    return pd.DataFrame([{f: z.get(f) for f in ZONE_FIELDS} for z in zones], columns=ZONE_FIELDS)


# This FIT reader never reads a position field or the user_profile message.
def read_fit(path: Path) -> tuple[pd.DataFrame, pd.DataFrame, str | None]:
    """Return the record points, the laps and the device product of one FIT file."""
    records, laps, device = [], [], None
    with fitdecode.FitReader(path) as reader:
        for frame in reader:
            if not isinstance(frame, fitdecode.FitDataMessage):
                continue

            def get(name: str):
                return frame.get_value(name, fallback=None)

            if frame.name == "record":
                row = {"timestamp": get("timestamp")}
                for column, names in RECORD_FIELDS.items():
                    row[column] = next((v for v in map(get, names) if v is not None), None)
                records.append(row)
            elif frame.name == "lap":
                laps.append({column: get(name) for column, name in LAP_FIELDS.items()})
            elif frame.name == "file_id" and device is None:
                device = str(get("garmin_product") or get("product") or "")
    points = pd.DataFrame(records, columns=["timestamp", *RECORD_FIELDS])
    points = points.dropna(subset=["timestamp"])
    points["timestamp"] = pd.to_datetime(points["timestamp"], utc=True)
    # Same rule as the Strava reader: records that share a timestamp are merged.
    points = points.groupby("timestamp", as_index=False, sort=True).first()
    return points, pd.DataFrame(laps, columns=list(LAP_FIELDS)), device


def build_fit_tables() -> tuple[pd.DataFrame, pd.DataFrame, dict[int, str]]:
    """Stack the points and laps of every FIT file."""
    point_frames, lap_frames, devices = [], [], {}
    for path in sorted(RAW_FIT.glob("*.fit")):
        activity_id = int(path.stem)
        points, laps, devices[activity_id] = read_fit(path)
        if points.empty:
            print(f"  {path.stem}: no record points")
        else:
            points.insert(0, "activity_id", activity_id)
            points.insert(1, "point_idx", range(len(points)))
            points.insert(3, "elapsed_s", (points["timestamp"] - points["timestamp"].iloc[0]).dt.total_seconds())
            points["distance_source"] = "device"
            point_frames.append(points)
        if not laps.empty:
            laps.insert(0, "activity_id", activity_id)
            laps.insert(1, "lap_idx", range(len(laps)))
            lap_frames.append(laps)
    points = pd.concat(point_frames, ignore_index=True)
    for col in points.columns.drop(["activity_id", "point_idx", "timestamp", "distance_source"]):
        points[col] = points[col].astype("float64")
    laps = pd.concat(lap_frames, ignore_index=True)
    laps["start_time"] = pd.to_datetime(laps["start_time"], utc=True)
    for col in ("intensity", "trigger"):
        laps[col] = laps[col].astype(str)
    return points, laps, devices


def main() -> None:
    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(resolve_api_key())
    with GarminPersonalApiClient(token.access_token) as client:
        runs = list_runs(client)
        counts = download(client, runs)

    STAGING.mkdir(parents=True, exist_ok=True)
    activities = build_activities()
    points, laps, devices = build_fit_tables()
    activities["device"] = activities["activityId"].map(devices)
    tables = {
        "garmin_activities": activities,
        "garmin_track_points": points,
        "garmin_laps": laps,
        "garmin_splits": build_splits(),
        "garmin_hr_zones": build_hr_zones(),
    }
    for name, df in tables.items():
        df.to_parquet(STAGING / f"{name}.parquet", index=False)

    print("Garmin ingest summary")
    print(f"  activities listed:  {len(runs)}")
    for kind, n in counts.items():
        print(f"  {kind} downloaded: {n}")
    for name, df in tables.items():
        print(f"  {name}.parquet rows: {len(df)}")


if __name__ == "__main__":
    main()
