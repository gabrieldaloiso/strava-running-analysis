"""Hourly air weather at the start of each run, from the Open-Meteo archive API.

The start position is rounded to 0.1 degree and used only to build the request.
Each raw response is cached in data/raw/weather/{source}_{activity_id}.json.
The staging file data/staging/weather.parquet holds no position.
A response whose start hour has no temperature yet (the archive lags a few days)
is not cached, so it is asked again on the next run.
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import pandas as pd

from running import RAW, STAGING
from running.ingest import garmin, strava

CACHE = RAW / "weather"
URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m"]
PAUSE_S = 0.2


def request_url(lat: float, lon: float, day: str) -> str:
    query = {
        "latitude": f"{round(lat, 1):.1f}",
        "longitude": f"{round(lon, 1):.1f}",
        "start_date": day,
        "end_date": day,
        "hourly": ",".join(HOURLY),
        "timezone": "GMT",
    }
    return f"{URL}?{urllib.parse.urlencode(query)}"


def hour_values(response: dict, start: datetime) -> dict | None:
    """Weather of the start hour, or None when the archive has no value yet."""
    hourly = response.get("hourly") or {}
    key = start.strftime("%Y-%m-%dT%H:00")
    if key not in (hourly.get("time") or []):
        return None
    i = hourly["time"].index(key)
    values = {name: hourly[name][i] for name in HOURLY}
    return None if values["temperature_2m"] is None else values


def starts() -> list[tuple[str, int, datetime, str | None]]:
    """(source, activity_id, start in UTC, Strava file name) of every run in raw."""
    out = []
    for path in sorted(garmin.RAW_JSON.glob("*.json")):
        a = json.loads(path.read_text(encoding="utf-8"))
        start = datetime.fromisoformat(a["startTimeGMT"]).replace(tzinfo=timezone.utc)
        out.append(("garmin", int(a["activityId"]), start, None))
    runs = strava.run_files().dropna(subset=["file_name"])
    points = pd.read_parquet(STAGING / "strava_track_points.parquet", columns=["activity_id", "timestamp"])
    first = points.groupby("activity_id")["timestamp"].min()
    for activity_id, file_name in runs.itertuples(index=False):
        if activity_id in first.index:
            out.append(("strava", int(activity_id), first[activity_id].to_pydatetime(), file_name))
    return out


def position(source: str, activity_id: int, file_name: str | None) -> tuple[float, float] | None:
    if source == "strava":
        return strava.start_position(file_name)
    a = json.loads((garmin.RAW_JSON / f"{activity_id}.json").read_text(encoding="utf-8"))
    lat, lon = a.get("startLatitude"), a.get("startLongitude")
    return None if lat is None or lon is None else (lat, lon)


def main() -> int:
    CACHE.mkdir(parents=True, exist_ok=True)
    rows, fetched, pending, failed = [], 0, 0, 0
    for source, activity_id, start, file_name in starts():
        path = CACHE / f"{source}_{activity_id}.json"
        if path.exists():
            response = json.loads(path.read_text(encoding="utf-8"))
        else:
            pos = position(source, activity_id, file_name)
            if pos is None:
                failed += 1
                continue
            if fetched:
                time.sleep(PAUSE_S)
            try:
                with urllib.request.urlopen(request_url(*pos, start.date().isoformat()), timeout=30) as resp:
                    response = json.load(resp)
            except OSError as exc:
                print(f"  weather request failed for {source} {activity_id}: {exc}")
                failed += 1
                continue
            fetched += 1
            if hour_values(response, start) is None:
                pending += 1
                continue
            garmin.write_json(path, response)
        values = hour_values(response, start)
        rows.append({
            "source": source,
            "activity_id": activity_id,
            "temperature_c": values["temperature_2m"],
            "humidity_pct": values["relative_humidity_2m"],
            "wind_kmh": values["wind_speed_10m"],
        })
    pd.DataFrame(rows).to_parquet(STAGING / "weather.parquet", index=False)
    print(f"Weather: {len(rows)} runs, {fetched} requests, {pending} not in the archive yet, {failed} failed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
