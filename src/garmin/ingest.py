"""Download Garmin running activities and rebuild the Garmin staging files.

Raw zone: data/raw/garmin/activities/{id}.json and data/raw/garmin/fit/{id}.fit.
Staging zone: data/staging/garmin_activities.parquet and garmin_track_points.parquet.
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

ROOT = Path(__file__).resolve().parents[2]
RAW_JSON = ROOT / "data/raw/garmin/activities"
RAW_FIT = ROOT / "data/raw/garmin/fit"
STAGING = ROOT / "data/staging"

START_DATE = "2026-08-13"
PAGE_SIZE = 100
FIT_PAUSE_S = 1
RETRY_WAITS_S = [2, 4, 8]

ACTIVITY_FIELDS = [
    "activityId", "activityName", "startTimeGMT", "startTimeLocal", "distance",
    "duration", "elapsedDuration", "movingDuration", "averageHR", "maxHR",
    "elevationGain", "averageRunningCadenceInStepsPerMinute", "fastestSplit_1000",
    "fastestSplit_1609", "fastestSplit_5000", "fastestSplit_10000",
]  # fmt: skip
POINT_COLUMNS = [
    "activity_id", "point_idx", "timestamp", "elapsed_s", "altitude_m",
    "distance_m", "heart_rate", "cadence", "speed_mps", "distance_source",
]  # fmt: skip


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


def download(client: GarminPersonalApiClient, runs: list[dict]) -> tuple[int, int]:
    """Write the missing JSON and FIT files. Return how many of each were written."""
    RAW_JSON.mkdir(parents=True, exist_ok=True)
    RAW_FIT.mkdir(parents=True, exist_ok=True)
    n_json = n_fit = 0
    for run in runs:
        activity_id = run["activityId"]
        json_path = RAW_JSON / f"{activity_id}.json"
        if not json_path.exists():
            write_atomic(json_path, json.dumps(run, ensure_ascii=False).encode("utf-8"))
            n_json += 1

        fit_path = RAW_FIT / f"{activity_id}.fit"
        if fit_path.exists():
            continue
        if n_fit:
            time.sleep(FIT_PAUSE_S)
        raw_zip = with_retry(client.download_activity, activity_id)
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".fit")]
            if not names:
                raise SystemExit(f"No FIT file in the ZIP of activity {activity_id}")
            preferred = f"{activity_id}_ACTIVITY.fit"
            write_atomic(fit_path, zf.read(preferred if preferred in names else names[0]))
        n_fit += 1
    return n_json, n_fit


def build_activities() -> pd.DataFrame:
    """One row per activity, whitelisted fields only."""
    rows = []
    for path in sorted(RAW_JSON.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        row = {field: raw.get(field) for field in ACTIVITY_FIELDS}
        row["typeKey"] = (raw.get("activityType") or {}).get("typeKey")
        rows.append(row)
    return pd.DataFrame(rows, columns=ACTIVITY_FIELDS + ["typeKey"])


# This FIT reader is separate from build.py on purpose.
# build.py decodes lat and lon, and this one never reads any position field.
def read_fit(path: Path) -> pd.DataFrame:
    """Read the record messages of one FIT file, without GPS positions."""
    rows = []
    with fitdecode.FitReader(path) as reader:
        for frame in reader:
            if not isinstance(frame, fitdecode.FitDataMessage) or frame.name != "record":
                continue

            def get(name: str):
                return frame.get_value(name, fallback=None)

            rows.append(
                {
                    "timestamp": get("timestamp"),
                    "altitude_m": get("enhanced_altitude") or get("altitude"),
                    "distance_m": get("distance"),
                    "heart_rate": get("heart_rate"),
                    "cadence": get("cadence"),
                    "speed_mps": get("enhanced_speed") or get("speed"),
                }
            )
    df = pd.DataFrame(rows, columns=POINT_COLUMNS[2:3] + POINT_COLUMNS[4:9])
    df = df.dropna(subset=["timestamp"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    # Same rule as build.py: records that share a timestamp are merged.
    return df.groupby("timestamp", as_index=False, sort=True).first()


def build_track_points() -> pd.DataFrame:
    """Stack the record messages of every FIT file."""
    frames = []
    for path in sorted(RAW_FIT.glob("*.fit")):
        df = read_fit(path)
        if df.empty:
            print(f"  {path.stem}: no record points")
            continue
        df.insert(0, "activity_id", int(path.stem))
        df.insert(1, "point_idx", range(len(df)))
        df["elapsed_s"] = (df["timestamp"] - df["timestamp"].iloc[0]).dt.total_seconds()
        df["distance_source"] = "device"
        frames.append(df)
    if not frames:
        return pd.DataFrame(columns=POINT_COLUMNS)
    points = pd.concat(frames, ignore_index=True)[POINT_COLUMNS]
    for col in ["altitude_m", "distance_m", "heart_rate", "speed_mps"]:
        points[col] = points[col].astype("float64")
    points["cadence"] = points["cadence"].astype("Int64")
    return points


def main() -> None:
    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(resolve_api_key())
    with GarminPersonalApiClient(token.access_token) as client:
        runs = list_runs(client)
        n_json, n_fit = download(client, runs)

    STAGING.mkdir(parents=True, exist_ok=True)
    activities = build_activities()
    activities.to_parquet(STAGING / "garmin_activities.parquet", index=False)
    points = build_track_points()
    points.to_parquet(STAGING / "garmin_track_points.parquet", index=False)

    print("Garmin ingest summary")
    print(f"  activities listed:  {len(runs)}")
    print(f"  JSON downloaded:    {n_json}")
    print(f"  FIT downloaded:     {n_fit}")
    print(f"  garmin_activities.parquet rows:   {len(activities)}")
    print(f"  garmin_track_points.parquet rows: {len(points)}")


if __name__ == "__main__":
    main()
