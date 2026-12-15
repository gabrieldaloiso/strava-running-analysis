"""Every headline number of the report, read once from the marts. The fiches and the figures use nothing else."""

from datetime import date

import duckdb
import numpy as np
import pandas as pd

from running.models import fitness
from running.models.common import SEMI_M, dist_label, load_efforts

STUDIES = ("1", "2", "2b", "3", "4", "5")


def rounded(value, digits: int = 3):
    """Plain JSON value. Missing numbers become None."""
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (date, pd.Timestamp)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    return value if isinstance(value, (str, int)) else round(float(value), digits)


def records(df: pd.DataFrame) -> list[dict]:
    return [{k: rounded(v) for k, v in row.items()} for row in df.to_dict("records")]


def collect(con: duckdb.DuckDBPyConnection) -> dict:
    out = {"data_until": rounded(con.execute("SELECT max(local_date) FROM core.runs").fetchall()[0][0]),
           "n_runs": con.execute("SELECT count(*) FROM core.runs").fetchall()[0][0], "studies": {}}  # fmt: skip
    results = con.execute("SELECT * FROM marts.study_results").df()
    for study in STUDIES:
        own = results[results["study"] == study].drop(columns="study")
        out["studies"][study] = {r["item"]: {k: v for k, v in r.items() if k != "item"} for r in records(own)}

    index = con.execute("SELECT * FROM marts.fitness_index ORDER BY month").df()
    out["fitness_index"] = records(index)
    known = index[index["is_complete"] & index["pace_s_per_km"].notna()]
    out["fitness_ends"] = {
        name: {"from": f"{part['month'].iloc[0]:%Y-%m}", "to": f"{part['month'].iloc[-1]:%Y-%m}",
               "pace_s_per_km": rounded(np.exp(np.log(part["pace_s_per_km"]).mean()), 1)}
        for name, part in (("first", known.head(3)), ("last", known.tail(3)))
    }  # fmt: skip

    for study, table in (("2", "forecast_backtest"), ("2b", "forecast_backtest_2b")):
        errors = con.execute(
            f"SELECT distance_m, avg(err_s) AS method_s, avg(err_r1_s) AS r1_s, avg(err_r2_s) AS r2_s "
            f"FROM marts.{table} GROUP BY 1 ORDER BY 1"
        ).df()
        errors.insert(1, "distance", errors["distance_m"].map(dist_label))
        out[f"past_errors_{study}"] = records(errors)
    out["performance_forecasts"] = records(con.execute("SELECT * FROM marts.performance_forecasts ORDER BY distance_m, month").df())
    out["marathon"] = records(con.execute("SELECT scénario, marathon_s, riegel_perso_s FROM marts.marathon_scenarios").df())
    out["intensity_monthly"] = records(con.execute(
        "SELECT month, covered_h, easy_pct, moderate_pct, hard_pct FROM marts.intensity_monthly ORDER BY month").df())  # fmt: skip
    runs = con.execute(
        "SELECT count(*), sum(distance_km), min(local_date), max(distance_km), count(*) FILTER (WHERE avg_hr IS NULL), min(local_date) FILTER (WHERE avg_hr IS NOT NULL) FROM core.runs"
    ).fetchall()[0]
    out["runs"] = {k: rounded(v, 2) for k, v in zip(("n", "km", "first", "longest_km", "no_hr", "first_hr"), runs)}
    hard = fitness.hard_vdot(load_efforts(con))
    out["hard_efforts"] = {f"{t:g}": int((hard["target_m"] == t).sum()) for t in (5000, 10000, SEMI_M)}
    shares = con.execute(
        "SELECT sum(easy_pct * covered_h), sum(moderate_pct * covered_h), sum(hard_pct * covered_h) FROM marts.intensity_monthly"
    ).fetchall()[0]
    total = con.execute("SELECT sum(covered_h) FROM marts.intensity_monthly").fetchall()[0][0]
    out["intensity_total"] = {k: rounded(v / total) for k, v in zip(("easy_pct", "moderate_pct", "hard_pct"), shares)}
    out["records"] = records(con.execute(
        "SELECT target_m, min(time_s) AS time_s, arg_min(run_date, time_s) AS run_date FROM marts.best_efforts "
        "WHERE distance_source <> 'haversine' AND target_m IN (5000, 10000, 15000, 21097.5, 30000) GROUP BY 1 ORDER BY 1"
    ).df())  # fmt: skip
    out["forecast_log_rows"] = con.execute("SELECT count(*) FROM marts.forecast_log").fetchall()[0][0]
    return out
