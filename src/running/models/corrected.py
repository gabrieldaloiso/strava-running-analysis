"""Study 2b: the forecasts of study 2 with one correction (docs/etudes/02b_previsions_corrigees.md).

The line uses the best hard effort of each month, the level that the v1 calibration factor assumes.
The replay of the past is exploratory. The correction was found on these data, so it validates nothing.
The official verdict comes from the forecasts logged each day, on hard efforts dated after REGISTERED_ON.
The forecast kept for a month is the last one logged in that month.
"""

import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import pandas as pd

from running import DB_PATH, forecast_log
from running.models.common import dist_label, write_mart, write_results
from running.models.forecast import ERRORS, MIN_EFFORTS, Forecaster, backtest, error_summary, load_inputs, verdict
from running.models.progression import FORECAST_MONTHS, TARGETS

REGISTERED_ON = date(2026, 12, 14)


def todays_rows(model: Forecaster) -> list[tuple]:
    """Forecasts 1 to 3 months ahead of the model origin, with both rules at that date."""
    ahead = [model.origin + pd.DateOffset(months=h) for h in range(1, FORECAST_MONTHS + 1)]
    rows = []
    for target in TARGETS:
        predicted = model.project(target, ahead)
        rules = model.v1.record_at(target, model.origin), model.last_hard(target)
        if predicted is not None and not np.isnan(rules).any():
            rows += [(target, h, month, p, *rules) for h, (month, p) in enumerate(zip(ahead, predicted), 1)]
    return rows


def prospective_tests(log: pd.DataFrame, hard: pd.DataFrame) -> pd.DataFrame:
    """Last forecast logged in each month against every later hard effort of its target months."""
    origin = log["logged_on"].dt.to_period("M")
    last = log[log["logged_on"] == log.groupby([origin, "distance_m"])["logged_on"].transform("max")]
    new = hard[pd.to_datetime(hard["date"]) > pd.Timestamp(REGISTERED_ON)]
    tests = last.merge(
        new[["run_id", "target_m", "month", "week", "time_s"]],
        left_on=["distance_m", "target_month"], right_on=["target_m", "month"],
    ).rename(columns={"time_s": "actual_s"})  # fmt: skip
    for error, column in zip(ERRORS, ("predicted_s", "r1_s", "r2_s")):
        tests[error] = (tests[column] - tests["actual_s"]).abs()
    return tests


def official_verdict(found: dict) -> str:
    n = found["n"]
    if n < MIN_EFFORTS:
        return f"en cours, {n} effort{'s' if n > 1 else ''} sur {MIN_EFFORTS}"
    return verdict(n, found["value"], found["r1"], found["r2"])


def main() -> int:
    today = datetime.now(ZoneInfo("Europe/Paris")).date()
    with duckdb.connect(str(DB_PATH)) as con:
        seg, hard, v1 = load_inputs(con)
        past = backtest(seg, hard, v1, best_only=True)
        write_mart(con, "forecast_backtest_2b", past.drop(columns="week"))

        model = Forecaster(seg, hard, v1, pd.Timestamp(today).to_period("M").to_timestamp(), best_only=True)
        added = forecast_log.append(today, todays_rows(model))
        log = forecast_log.read()
        write_mart(con, "forecast_log", log)
        print(f"  forecast log: {added} rows added, {len(log)} in total")

        tests = prospective_tests(log, hard)
        results = []
        for target in TARGETS:
            found = error_summary(tests[tests["distance_m"] == target])
            results.append({"item": f"prospective_{target:g}", "label": f"Verdict officiel sur {dist_label(target)}",
                            "criterion": f"MAE sous R1 et R2, avec au moins {MIN_EFFORTS} efforts datés après l'enregistrement (14/12/2026)",
                            "verdict": official_verdict(found), **found})  # fmt: skip
        for target in TARGETS:
            results.append({"item": f"past_{target:g}", "label": f"Erreur moyenne sur le passé, {dist_label(target)}",
                            "criterion": "aucun, ne valide rien", "verdict": "exploratoire, après coup",
                            **error_summary(past[past["distance_m"] == target])})  # fmt: skip
        write_results(con, "2b", results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
