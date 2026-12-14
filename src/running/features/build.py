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

from running import DB_PATH, athlete
from running.features import heart_rate, segments


def run_loads(points: pd.DataFrame, runs: pd.DataFrame, hr_rest: float, hr_max: float) -> pd.DataFrame:
    """Coverage and TRIMP of each run, from the interpolated heart rate of its points.

    Runs covered under 50 %, or without heart rate, get a TRIMP estimated from duration and speed.
    The model is fitted on the runs covered at 80 % or more.
    """
    rows = []
    for run_id, p in points.groupby("run_id", sort=False):
        t, hr = p["elapsed_s"].to_numpy(), p["heart_rate_filled"].to_numpy()
        covered = heart_rate.coverage(t, hr)
        load = heart_rate.scale_trimp(heart_rate.trimp(t, hr, hr_rest, hr_max), covered)
        rows.append({"run_id": run_id, "hr_coverage": covered, "trimp": load})
    out = runs.merge(pd.DataFrame(rows), on="run_id", how="left")
    out["hr_coverage"] = out["hr_coverage"].fillna(0.0)
    minutes = out["moving_time_s"] / 60
    speed = out["distance_km"] * 1000 / out["moving_time_s"]
    known = (out["hr_coverage"] >= heart_rate.USABLE_SHARE) & (out["trimp"] > 0)
    coef = heart_rate.fit_trimp_model(minutes[known], speed[known], out.loc[known, "trimp"])
    unknown = out["trimp"].isna()
    out["trimp_scaled"] = ~unknown & (out["hr_coverage"] < 1)
    out["trimp_estimated"] = unknown
    out.loc[unknown, "trimp"] = heart_rate.predict_trimp(coef, minutes[unknown], speed[unknown])
    return out


def daily_load(runs: pd.DataFrame, last_day) -> pd.DataFrame:
    """One row per day from the first run to last_day, rest days included, with the fitness and fatigue model."""
    daily = runs.assign(day=pd.to_datetime(runs["local_date"])).groupby("day").agg(
        load=("trimp", "sum"), n_runs=("run_id", "size"),
        n_scaled=("trimp_scaled", "sum"), n_estimated=("trimp_estimated", "sum"),
    )  # fmt: skip
    daily = daily.reindex(pd.date_range(daily.index.min(), last_day, freq="D"), fill_value=0)
    daily.index.name = "day"
    return pd.concat([daily, heart_rate.fitness_fatigue(daily["load"])], axis=1)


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
    body = athlete.load()
    con = duckdb.connect(str(DB_PATH))
    points = con.execute(
        "SELECT run_id, point_idx, elapsed_s, distance_m, altitude_m, heart_rate "
        "FROM core.track_points ORDER BY run_id, point_idx"
    ).df()

    filled, segment_frames = [], []
    for run_id, p in points.groupby("run_id", sort=False):
        t = p["elapsed_s"].to_numpy()
        hr = heart_rate.interpolate(t, p["heart_rate"].to_numpy())
        filled.append(hr)
        seg = segments.split_km(t, p["distance_m"].to_numpy(), p["altitude_m"].to_numpy(), hr)
        seg.insert(0, "run_id", run_id)
        segment_frames.append(seg)
    points["heart_rate_filled"] = np.concatenate(filled)

    runs = con.execute("SELECT run_id, moving_time_s, distance_km, local_date FROM core.runs").df()
    metrics = run_loads(points, runs, body.hr_rest, body.hr_max)
    add_columns(con, "core.track_points", points[["run_id", "point_idx", "heart_rate_filled"]], ["run_id", "point_idx"])
    add_columns(con, "core.runs", metrics[["run_id", "hr_coverage", "trimp", "trimp_scaled", "trimp_estimated"]],
                ["run_id"])

    con.register("seg", pd.concat(segment_frames, ignore_index=True))
    con.execute(
        "CREATE OR REPLACE TABLE core.segments_1km AS "
        "SELECT s.*, r.local_date, r.device, r.temperature_c "
        "FROM seg AS s JOIN core.runs AS r USING (run_id) ORDER BY run_id, km_index"
    )
    con.unregister("seg")

    # Days are Europe/Paris dates, up to today.
    daily = daily_load(metrics, datetime.now(ZoneInfo("Europe/Paris")).date()).reset_index()
    daily["day"] = daily["day"].dt.date
    con.register("daily", daily)
    con.execute("CREATE OR REPLACE TABLE core.daily_load AS SELECT * FROM daily ORDER BY day")
    con.unregister("daily")

    n_usable, n_segments = con.execute("SELECT count(*) FILTER (WHERE hr_usable), count(*) FROM core.segments_1km").fetchone()
    print(f"Usable segments: {n_usable}/{n_segments}")
    print(f"TRIMP scaled for {int(metrics['trimp_scaled'].sum())} runs, "
          f"estimated for {int(metrics['trimp_estimated'].sum())} runs")
    for table in ("core.segments_1km", "core.daily_load"):
        print(f"{table}: {con.execute(f'SELECT count(*) FROM {table}').fetchone()[0]} rows")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
