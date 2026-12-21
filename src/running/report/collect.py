"""Every headline number of the report, read once from the marts. The README uses nothing else."""

from datetime import date

import duckdb
import numpy as np
import pandas as pd

from running.models.common import dist_label
from running.publish import DASHBOARD_SQL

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


def public(con: duckdb.DuckDBPyConnection, tab: str) -> list[dict]:
    return records(con.execute(DASHBOARD_SQL[tab]).df())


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
    # The README shows the numbers of the public tabs, so it reads the same queries.
    out["overview"] = public(con, "overview_kpis")[0]
    out["records"] = public(con, "personal_records")
    # First month with a time on each distance, to show the way covered.
    first = {}
    for row in public(con, "record_progression_monthly"):
        first.setdefault(row["distance_label"], row)
    out["first_records"] = list(first.values())
    out["scenarios"] = public(con, "forecast_scenarios")
    out["first_month"], out["last_month"] = map(rounded, con.execute("SELECT min(month), max(month) FROM marts.run_months").fetchall()[0])
    out["forecast_log_rows"] = con.execute("SELECT count(*) FROM marts.forecast_log").fetchall()[0][0]
    return out
