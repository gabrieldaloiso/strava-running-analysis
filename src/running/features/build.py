"""Add the heart rate features to core and build core.segments_1km and core.daily_load.

Runs after sql/20_core.sql. Adds heart_rate_filled to core.track_points,
and hr_coverage, trimp, trimp_scaled and trimp_estimated to core.runs.
"""

import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import pandas as pd

from running import DB_PATH
from running.features import heart_rate, segments


def hr_bounds(con: duckdb.DuckDBPyConnection) -> tuple[float, float]:
    """Resting and max heart rate of the Garmin zones. The running zones win over the default ones."""
    zones = con.execute(
        "SELECT sport, restingHeartRateUsed, maxHeartRateUsed FROM staging.garmin_hr_zones "
        "ORDER BY sport = 'RUNNING' DESC, sport = 'DEFAULT' DESC"
    ).fetchall()
    if not zones:
        raise SystemExit("No heart rate zones in staging.garmin_hr_zones. Run the Garmin ingest first.")
    return float(zones[0][1]), float(zones[0][2])


def add_columns(con: duckdb.DuckDBPyConnection, table: str, df: pd.DataFrame, keys: list[str]) -> None:
    """Rebuild a core table with the extra columns of df, joined on keys."""
    con.register("extra", df)
    on = " AND ".join(f"t.{k} = e.{k}" for k in keys)
    con.execute(
        f"CREATE OR REPLACE TABLE {table} AS SELECT t.*, e.* EXCLUDE ({', '.join(keys)}) "
        f"FROM {table} AS t LEFT JOIN extra AS e ON {on} ORDER BY {', '.join('t.' + k for k in keys)}"
    )
    con.unregister("extra")


def main() -> int:
    con = duckdb.connect(str(DB_PATH))
    hr_rest, hr_max = hr_bounds(con)
    points = con.execute(
        "SELECT run_id, point_idx, elapsed_s, distance_m, altitude_m, heart_rate "
        "FROM core.track_points ORDER BY run_id, point_idx"
    ).df()

    filled, run_rows, segment_frames = [], [], []
    for run_id, p in points.groupby("run_id", sort=False):
        t = p["elapsed_s"].to_numpy()
        hr = heart_rate.interpolate(t, p["heart_rate"].to_numpy())
        filled.append(pd.DataFrame({"run_id": run_id, "point_idx": p["point_idx"], "heart_rate_filled": hr}))
        covered = heart_rate.coverage(t, hr)
        run_rows.append({
            "run_id": run_id,
            "hr_coverage": covered,
            # Scaled to the whole duration. NaN when too little of the run is covered.
            "trimp": heart_rate.scale_trimp(heart_rate.trimp(t, hr, hr_rest, hr_max), covered),
        })
        seg = segments.split_km(t, p["distance_m"].to_numpy(), p["altitude_m"].to_numpy(), hr)
        seg.insert(0, "run_id", run_id)
        segment_frames.append(seg)

    runs = con.execute("SELECT run_id, moving_time_s, distance_km, local_date FROM core.runs").df()
    metrics = runs.merge(pd.DataFrame(run_rows), on="run_id", how="left")
    metrics["hr_coverage"] = metrics["hr_coverage"].fillna(0.0)
    # Runs covered under 50 %, or without heart rate, get a TRIMP estimated from duration and speed.
    # The model is fitted on the runs covered at 80 % or more.
    minutes = metrics["moving_time_s"] / 60
    speed = metrics["distance_km"] * 1000 / metrics["moving_time_s"]
    known = (metrics["hr_coverage"] >= heart_rate.USABLE_SHARE) & (metrics["trimp"] > 0)
    coef = heart_rate.fit_trimp_model(minutes[known], speed[known], metrics.loc[known, "trimp"])
    metrics["trimp_estimated"] = metrics["trimp"].isna()
    metrics["trimp_scaled"] = ~metrics["trimp_estimated"] & (metrics["hr_coverage"] < 1)
    metrics.loc[metrics["trimp_estimated"], "trimp"] = heart_rate.predict_trimp(
        coef, minutes[metrics["trimp_estimated"]], speed[metrics["trimp_estimated"]]
    )

    add_columns(con, "core.track_points", pd.concat(filled, ignore_index=True), ["run_id", "point_idx"])
    add_columns(con, "core.runs", metrics[["run_id", "hr_coverage", "trimp", "trimp_scaled", "trimp_estimated"]],
                ["run_id"])

    con.register("seg", pd.concat(segment_frames, ignore_index=True))
    con.execute(
        "CREATE OR REPLACE TABLE core.segments_1km AS "
        "SELECT s.*, r.local_date, r.device, r.temperature_c "
        "FROM seg AS s JOIN core.runs AS r USING (run_id) ORDER BY run_id, km_index"
    )
    con.unregister("seg")

    # One row per day in Europe/Paris, from the first run to today, rest days included.
    today = datetime.now(ZoneInfo("Europe/Paris")).date()
    days = pd.date_range(metrics["local_date"].min(), today, freq="D")
    daily = metrics.assign(local_date=pd.to_datetime(metrics["local_date"])).groupby("local_date").agg(
        load=("trimp", "sum"), n_runs=("run_id", "size"),
        n_scaled=("trimp_scaled", "sum"), n_estimated=("trimp_estimated", "sum")
    )
    daily = daily.reindex(days, fill_value=0)
    daily = pd.concat([daily, heart_rate.fitness_fatigue(daily["load"])], axis=1)
    daily.index.name = "day"
    con.register("daily", daily.reset_index().assign(day=lambda d: d["day"].dt.date))
    con.execute("CREATE OR REPLACE TABLE core.daily_load AS SELECT * FROM daily ORDER BY day")
    con.unregister("daily")

    n_usable, n_segments = con.execute("SELECT count(*) FILTER (WHERE hr_usable), count(*) FROM core.segments_1km").fetchone()
    print(f"Heart rate zones: rest and max read from Garmin. Usable segments: {n_usable}/{n_segments}")
    print(f"TRIMP scaled for {int(metrics['trimp_scaled'].sum())} runs, "
          f"estimated for {int(metrics['trimp_estimated'].sum())} runs")
    for table in ("core.segments_1km", "core.daily_load"):
        print(f"{table}: {con.execute(f'SELECT count(*) FROM {table}').fetchone()[0]} rows")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
