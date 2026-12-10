"""Build the staging layer from the raw Strava export.

This script is the data engineering part of the project. It reads the binary
GPS files (.fit, .fit.gz, .gpx) and the raw activities.csv, then writes:

- data/staging/track_points.parquet : one row per GPS point, as recorded
- data/strava.duckdb : a database with the raw tables ready for SQL work

No cleaning or business logic happens here on purpose.
Cleaning happens in sql/02_clean_runs.sql, analysis in SQL and the notebook.
"""

from __future__ import annotations

import gzip
import io
import math
import sys
from pathlib import Path

import duckdb
import fitdecode
import gpxpy
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "strava_export"
STAGING_DIR = ROOT / "data" / "staging"
DB_PATH = ROOT / "data" / "strava.duckdb"

RUN_TYPE = "Course à pied"
SEMICIRCLE_TO_DEG = 180 / 2**31
EARTH_RADIUS_M = 6_371_000


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the distance in meters between two GPS points."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def read_fit(raw: bytes) -> pd.DataFrame:
    """Read the record messages of a FIT file."""
    rows = []
    with fitdecode.FitReader(io.BytesIO(raw)) as reader:
        for frame in reader:
            if not isinstance(frame, fitdecode.FitDataMessage) or frame.name != "record":
                continue

            def get(name: str):
                return frame.get_value(name, fallback=None)

            lat, lon = get("position_lat"), get("position_long")
            rows.append(
                {
                    "timestamp": get("timestamp"),
                    "lat": lat * SEMICIRCLE_TO_DEG if lat is not None else None,
                    "lon": lon * SEMICIRCLE_TO_DEG if lon is not None else None,
                    "altitude_m": get("enhanced_altitude") or get("altitude"),
                    "distance_m": get("distance"),
                    "heart_rate": get("heart_rate"),
                    "cadence": get("cadence"),
                    "speed_mps": get("enhanced_speed") or get("speed"),
                }
            )
    return pd.DataFrame(rows)


def read_gpx(raw: bytes) -> pd.DataFrame:
    """Read the track points of a GPX file."""
    gpx = gpxpy.parse(raw.decode("utf-8"))
    rows = []
    for track in gpx.tracks:
        for segment in track.segments:
            for p in segment.points:
                hr = cad = None
                # Heart rate and cadence live in Garmin extensions when present.
                for ext in p.extensions:
                    for child in ext.iter():
                        tag = child.tag.split("}")[-1]
                        if tag == "hr":
                            hr = float(child.text)
                        elif tag == "cad":
                            cad = float(child.text)
                rows.append(
                    {
                        "timestamp": p.time,
                        "lat": p.latitude,
                        "lon": p.longitude,
                        "altitude_m": p.elevation,
                        "distance_m": None,
                        "heart_rate": hr,
                        "cadence": cad,
                        "speed_mps": None,
                    }
                )
    return pd.DataFrame(rows)


def read_track(path: Path) -> tuple[pd.DataFrame, str]:
    """Read one track file and return its points and the distance source."""
    raw = path.read_bytes()
    if path.name.endswith(".gz"):
        raw = gzip.decompress(raw)
    name = path.name.removesuffix(".gz")
    df = read_fit(raw) if name.endswith(".fit") else read_gpx(raw)

    df = df.dropna(subset=["timestamp"]).copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    # Some devices split one instant into several records (GPS in one, heart rate in another).
    # Merging them by timestamp keeps the first non empty value of each field.
    df = df.groupby("timestamp", as_index=False, sort=True).first()

    source = "device"
    coverage = df["distance_m"].notna().mean()
    if coverage >= 0.05 and df["distance_m"].max() > 0:
        if coverage < 0.99:
            # Phone recordings store the distance on some points only.
            # The missing values are filled by linear interpolation over time.
            source = "device_interpolated"
            secs = (df["timestamp"] - df["timestamp"].iloc[0]).dt.total_seconds()
            filled = pd.Series(df["distance_m"].astype(float).values, index=secs.values)
            filled = filled.interpolate(method="index", limit_direction="both")
            df["distance_m"] = filled.values
    else:
        # GPX files have no distance field.
        # In that case the distance is computed from GPS positions.
        source = "haversine"
        dist = [0.0]
        for i in range(1, len(df)):
            a, b = df.iloc[i - 1], df.iloc[i]
            if pd.isna(a.lat) or pd.isna(b.lat):
                dist.append(dist[-1])
            else:
                dist.append(dist[-1] + haversine_m(a.lat, a.lon, b.lat, b.lon))
        df["distance_m"] = dist
    return df, source


def build_track_points(activities: pd.DataFrame) -> pd.DataFrame:
    """Read every run track and stack them into one table."""
    frames, failures = [], []
    for activity_id, file_name in activities[["activity_id", "file_name"]].itertuples(index=False):
        if pd.isna(file_name):
            failures.append((activity_id, "no file"))
            continue
        try:
            df, source = read_track(RAW_DIR / file_name)
        except Exception as exc:  # noqa: BLE001
            failures.append((activity_id, str(exc)))
            continue
        if df.empty:
            failures.append((activity_id, "no points"))
            continue
        df.insert(0, "activity_id", activity_id)
        df.insert(1, "point_idx", range(len(df)))
        df["elapsed_s"] = (df["timestamp"] - df["timestamp"].iloc[0]).dt.total_seconds()
        df["distance_source"] = source
        frames.append(df)

    print(f"Tracks read: {len(frames)}  failed: {len(failures)}")
    for activity_id, reason in failures:
        print(f"  {activity_id}: {reason}")

    points = pd.concat(frames, ignore_index=True)
    cols = [
        "activity_id", "point_idx", "timestamp", "elapsed_s", "lat", "lon",
        "altitude_m", "distance_m", "heart_rate", "cadence", "speed_mps", "distance_source",
    ]  # fmt: skip
    return points[cols]


def main() -> int:
    csv_path = RAW_DIR / "activities.csv"
    if not csv_path.exists():
        print(f"Missing {csv_path}. Unzip the Strava export there first.")
        return 1

    raw = pd.read_csv(csv_path)
    runs = raw[raw["Type d'activité"] == RUN_TYPE].rename(
        columns={"ID de l'activité": "activity_id", "Nom du fichier": "file_name"}
    )
    print(f"Activities in export: {len(raw)}  runs: {len(runs)}")

    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    points = build_track_points(runs)
    points_path = STAGING_DIR / "track_points.parquet"
    points.to_parquet(points_path, index=False)
    print(f"Track points: {len(points):,} rows -> {points_path.relative_to(ROOT)}")

    DB_PATH.unlink(missing_ok=True)
    con = duckdb.connect(str(DB_PATH))
    # The CSV is kept as text so that type conversion stays part of the analysis work.
    con.execute(
        "CREATE TABLE raw_activities AS SELECT * FROM read_csv(?, all_varchar = true, header = true)",
        [str(csv_path)],
    )
    con.execute(
        "CREATE TABLE track_points AS SELECT *, 'strava' AS source FROM read_parquet(?)",
        [str(points_path)],
    )
    # Garmin staging files come from make ingest. The merge itself happens in sql/02.
    garmin = {
        "raw_garmin_activities": STAGING_DIR / "garmin_activities.parquet",
        "raw_garmin_track_points": STAGING_DIR / "garmin_track_points.parquet",
    }
    for table, path in garmin.items():
        if not path.exists():
            print(f"Missing {path.relative_to(ROOT)}. Run make ingest first.")
            con.close()
            return 1
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_parquet(?)", [str(path)])
    for table in ("raw_activities", "track_points", *garmin):
        n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        print(f"DuckDB table {table}: {n:,} rows")
    con.close()
    print(f"Database ready -> {DB_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
