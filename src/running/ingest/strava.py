"""Build the Strava staging file from the frozen export.

It reads the binary GPS files (.fit, .fit.gz, .gpx) and writes
data/staging/strava_track_points.parquet, one row per point, without positions.
activities.csv is loaded into DuckDB by sql/10_staging.sql with a whitelist of columns.
No cleaning or business logic happens here on purpose.
"""

from __future__ import annotations

import gzip
import io
import math
import sys
from pathlib import Path

import fitdecode
import gpxpy
import pandas as pd

from running import RAW, ROOT, STAGING

RAW_DIR = RAW / "strava_export"
STAGING_DIR = STAGING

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
    """Read every run track and stack them into one table, without positions."""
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
    # lat and lon are dropped here. They only served to compute haversine distances.
    cols = [
        "activity_id", "point_idx", "timestamp", "elapsed_s",
        "altitude_m", "distance_m", "heart_rate", "cadence", "speed_mps", "distance_source",
    ]  # fmt: skip
    return points[cols]


def start_position(file_name: str) -> tuple[float, float] | None:
    """First recorded position of a track. Used only for the weather request."""
    df, _ = read_track(RAW_DIR / file_name)
    df = df.dropna(subset=["lat", "lon"])
    return None if df.empty else (float(df["lat"].iloc[0]), float(df["lon"].iloc[0]))


def run_files() -> pd.DataFrame:
    """Run ids and track file names from activities.csv. No other column is read."""
    raw = pd.read_csv(RAW_DIR / "activities.csv", usecols=["ID de l'activité", "Type d'activité", "Nom du fichier"])
    runs = raw[raw["Type d'activité"] == RUN_TYPE]
    return runs.rename(columns={"ID de l'activité": "activity_id", "Nom du fichier": "file_name"})[
        ["activity_id", "file_name"]
    ]


def main() -> int:
    if not (RAW_DIR / "activities.csv").exists():
        print(f"Missing {RAW_DIR / 'activities.csv'}. Unzip the Strava export there first.")
        return 1
    runs = run_files()
    print(f"Runs in export: {len(runs)}")
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    points = build_track_points(runs)
    points_path = STAGING_DIR / "strava_track_points.parquet"
    points.to_parquet(points_path, index=False)
    print(f"Track points: {len(points):,} rows -> {points_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
