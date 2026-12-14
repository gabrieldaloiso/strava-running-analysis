"""Helpers shared by the models: formats, VDOT, database access, rolling origins and the bootstrap by week."""

from collections.abc import Callable, Iterator
from datetime import date

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import brentq

SEMI_M = 21097.5
MARATHON_M = 42195
N_BOOT = 2000
SEED = 20261210


# Formats ---------------------------------------------------------------


def fmt_time(seconds: float) -> str:
    """Turn a number of seconds into h:mm:ss text."""
    s = int(round(seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def fmt_num(x: float, digits: int = 1) -> str:
    """Number with a French decimal comma."""
    return f"{x:.{digits}f}".replace(".", ",")


def dist_label(target_m: float) -> str:
    return "semi" if target_m == SEMI_M else f"{target_m / 1000:g} km"


# VDOT ------------------------------------------------------------------


def vdot(distance_m, time_s):
    """Daniels VDOT from a distance in meters and a time in seconds."""
    t = time_s / 60  # time in minutes
    v = distance_m / t  # speed in meters per minute
    vo2 = -4.60 + 0.182258 * v + 0.000104 * v**2
    pct_max = 0.8 + 0.1894393 * np.exp(-0.012778 * t) + 0.2989558 * np.exp(-0.1932605 * t)
    return vo2 / pct_max


def time_from_vdot(distance_m: float, target_vdot: float) -> float:
    """Time in seconds on distance_m that gives target_vdot."""
    return brentq(lambda t: vdot(distance_m, t) - target_vdot, distance_m / 8, distance_m / 1.5)


# Data ------------------------------------------------------------------


def load_runs(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Runs with their Europe/Paris date, latest first."""
    runs = con.execute("SELECT run_id, local_date AS date, distance_km FROM core.runs ORDER BY start_time DESC").df()
    runs["date"] = pd.to_datetime(runs["date"]).dt.date
    return runs


def load_efforts(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Reliable efforts with their Europe/Paris date. Haversine efforts are dropped."""
    efforts = con.execute(
        "SELECT run_id, target_m, time_s, is_hard, local_date AS date FROM core.efforts "
        "WHERE distance_source <> 'haversine' ORDER BY run_id, target_m"
    ).df()
    efforts["date"] = pd.to_datetime(efforts["date"]).dt.date
    return efforts


def write_mart(con: duckdb.DuckDBPyConnection, table: str, df: pd.DataFrame) -> None:
    """Replace one table of the marts schema. Timestamps become dates, because no mart needs a time of day."""
    times = df.select_dtypes("datetime").columns
    df = df.assign(**{c: df[c].dt.date for c in times})
    con.register("mart_df", df)
    con.execute(f"CREATE OR REPLACE TABLE marts.{table} AS SELECT * FROM mart_df")
    con.unregister("mart_df")


# Validation ------------------------------------------------------------


def rolling_origins(
    months: pd.DatetimeIndex, min_history: int = 6, horizons: tuple[int, ...] = (1, 2, 3)
) -> Iterator[tuple[pd.Timestamp, dict[int, pd.Timestamp]]]:
    """Each month with enough history, and the months to predict from it, by horizon.

    The caller must use data up to the origin only.
    """
    for i in range(min_history - 1, len(months)):
        future = {h: months[i + h] for h in horizons if i + h < len(months)}
        if future:
            yield months[i], future


def week_start(dates) -> pd.Series:
    """Monday of the week of each date."""
    d = pd.to_datetime(pd.Series(dates))
    return d - pd.to_timedelta(d.dt.day_of_week, unit="D")


def week_bootstrap(
    frames: list[pd.DataFrame], stat: Callable[..., float | np.ndarray], n: int = N_BOOT, seed: int = SEED
) -> np.ndarray:
    """Values of stat on n resamples of whole weeks, one row per resample.

    Each frame needs a week column. The same weeks are drawn for every frame,
    so runs of one week always stay together.
    """
    rng = np.random.default_rng(seed)
    groups = [{w: np.asarray(ix) for w, ix in f.groupby("week").indices.items()} for f in frames]
    weeks = sorted(set().union(*groups))
    empty = np.array([], dtype=int)
    out = []
    for _ in range(n):
        draw = [weeks[i] for i in rng.integers(0, len(weeks), len(weeks))]
        sample = [f.iloc[np.concatenate([g.get(w, empty) for w in draw])] for f, g in zip(frames, groups)]
        out.append(np.atleast_1d(stat(*sample)))
    return np.array(out, dtype=float)


def interval(draws: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """95 % percentile interval of each column. Resamples where a value is undefined are left out."""
    low, high = np.nanpercentile(draws, [2.5, 97.5], axis=0)
    return low, high


# Study results ---------------------------------------------------------

RESULT_COLUMNS = {
    "study": "VARCHAR", "item": "VARCHAR", "label": "VARCHAR", "unit": "VARCHAR",
    "value": "DOUBLE", "low": "DOUBLE", "high": "DOUBLE", "n": "INTEGER",
    "criterion": "VARCHAR", "verdict": "VARCHAR", "note": "VARCHAR",
}  # fmt: skip


def write_results(con: duckdb.DuckDBPyConnection, study: str, rows: list[dict]) -> None:
    """Replace the rows of one study in marts.study_results. low and high are the 95 % interval."""
    columns = ", ".join(f"{c} {t}" for c, t in RESULT_COLUMNS.items())
    con.execute(f"CREATE TABLE IF NOT EXISTS marts.study_results ({columns})")
    con.execute("DELETE FROM marts.study_results WHERE study = ?", [study])
    for row in rows:
        values = [study, *(row.get(c) for c in list(RESULT_COLUMNS)[1:])]
        values = [None if isinstance(v, float) and np.isnan(v) else v for v in values]
        con.execute(f"INSERT INTO marts.study_results VALUES ({', '.join('?' * len(values))})", values)
        low, high = row.get("low"), row.get("high")
        span = "" if low is None else f" [{low:.3f} ; {high:.3f}]"
        value = "" if row.get("value") is None else f"{row['value']:.3f}{span} {row.get('unit') or ''}"
        print(f"  {row['item']}: {value} n={row.get('n')} | {row.get('verdict') or ''} | {row.get('note') or ''}")


def month_start(dates) -> pd.Series:
    """First day of the month of each date."""
    return pd.to_datetime(pd.Series(dates)).dt.to_period("M").dt.to_timestamp()
