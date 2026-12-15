"""Study 2: all out performance forecasts on 5 km, 10 km and the half (docs/etudes/02_previsions.md).

At the end of each month, with the data known at that date only:
1. fit the fitness index of study 1 again and project it with the plateau curve of v1,
2. fit a line from the index to the VDOT of the hard efforts of the same month,
3. turn the projected VDOT into a time, with the calibration factor of v1.
Each forecast is compared with every hard effort of the next 1 to 3 months.

Choices where the study sheet leaves room, written before the first run:
- The index is a speed in m/s, so it rises with fitness like the plateau curve.
- The line uses the hard efforts from 5 to 30 km and needs at least 2 months.
- The history starts at the first month with an index. The first origin is the 6th month.
- An effort can be tested from up to 3 origins. The minimum of 8 counts distinct efforts.
- The method and both rules are compared on the same tests.
- The 10 km margin is applied in percent to the other distances.

A distance that is not validated gets an estimate of the day, not a forecast (criterion 3).
performance_forecasts also gives the last hard effort of each distance with the R2 error as margin.
R2 is the best rule of the backtest, so Power BI shows it as the headline.

Known limit, seen in the first results and not corrected, because the method was fixed before them:
the line gives the mean VDOT of the hard efforts, long ones included, while the v1 factor assumes
the best VDOT of the month. Both push the forecasts towards slower times.
Study 2b (corrected.py) changes that single point, with best_only.
"""

import sys

import duckdb
import numpy as np
import pandas as pd

from running import DB_PATH
from running.models import fitness
from running.models.common import (
    dist_label,
    fmt_num,
    interval,
    load_efforts,
    load_runs,
    rolling_origins,
    time_from_vdot,
    week_bootstrap,
    write_mart,
    write_results,
)
from running.models.progression import FORECAST_MONTHS, TARGETS, Progression, fit_plateau, plateau

MIN_EFFORTS = 8
ERRORS = ["err_s", "err_r1_s", "err_r2_s"]


class Forecaster:
    """Everything known at the end of one month. best_only fits the line on the best hard effort of each month."""

    def __init__(
        self, seg: pd.DataFrame, hard: pd.DataFrame, v1: Progression, origin: pd.Timestamp, best_only: bool = False
    ) -> None:
        self.v1, self.origin = v1, origin
        self.hard = hard[hard["month"] <= origin]
        seg = seg[seg["month"] <= origin]
        months = pd.date_range(seg["month"].min(), origin, freq="MS")
        self.index = pd.Series(np.exp(fitness.fit(seg, months)[1]), index=months).dropna()
        level = self.hard.loc[self.hard.groupby("month")["vdot"].idxmax()] if best_only else self.hard
        x = level["month"].map(self.index)
        known = x.notna()
        self.line = np.polyfit(x[known], level.loc[known, "vdot"], 1) if x[known].nunique() >= 2 else None
        self.params = fit_plateau(self.days(self.index.index), self.index.to_numpy())

    def days(self, months) -> np.ndarray:
        return (pd.DatetimeIndex(months) - self.index.index[0]).days.to_numpy()

    def times(self, target_m: float, index) -> np.ndarray | None:
        """All out times for given values of the index."""
        factor = self.v1.calibration(target_m, self.origin)
        if self.line is None or factor is None:
            return None
        return np.array([time_from_vdot(target_m, v) for v in np.polyval(self.line, index)]) * factor

    def project(self, target_m: float, months) -> np.ndarray | None:
        return None if self.params is None else self.times(target_m, plateau(self.days(months), *self.params))

    def last_hard(self, target_m: float) -> float:
        own = self.hard[self.hard["target_m"] == target_m].sort_values("date")
        return own["time_s"].iloc[-1] if len(own) else np.nan


def backtest(seg: pd.DataFrame, hard: pd.DataFrame, v1: Progression, best_only: bool = False) -> pd.DataFrame:
    """One row per origin and hard effort, with the errors of the method, R1 and R2."""
    rows = []
    for origin, future in rolling_origins(fitness.month_range(seg["local_date"])):
        model = Forecaster(seg, hard, v1, origin, best_only)
        for target in TARGETS:
            predicted = model.project(target, list(future.values()))
            r1, r2 = v1.record_at(target, origin), model.last_hard(target)
            if predicted is None or np.isnan(r1) or np.isnan(r2):
                continue
            for (h, month), p in zip(future.items(), predicted):
                for e in hard[(hard["target_m"] == target) & (hard["month"] == month)].itertuples():
                    rows.append({"distance_m": float(target), "origin": origin.date(), "horizon": h,
                                 "run_id": e.run_id, "week": e.week, "actual_s": e.time_s, "predicted_s": p,
                                 "err_s": abs(p - e.time_s), "err_r1_s": abs(r1 - e.time_s),
                                 "err_r2_s": abs(r2 - e.time_s)})  # fmt: skip
    return pd.DataFrame(rows, columns=["distance_m", "origin", "horizon", "run_id", "week", "actual_s",
                                       "predicted_s", *ERRORS])  # fmt: skip


def verdict(n_efforts: int, mae: float, r1: float, r2: float) -> str:
    if n_efforts < MIN_EFFORTS:
        return "données insuffisantes"
    return "validé" if mae < r1 and mae < r2 else "non validé"


def error_summary(tests: pd.DataFrame) -> dict:
    """Mean error of the method with its interval, then both rules, for the tests of one distance."""
    if tests.empty:
        return {"n": 0}

    def stat(s: pd.DataFrame) -> np.ndarray:
        m = s[ERRORS].mean().to_numpy()
        return np.array([m[0], m[0] - m[1], m[0] - m[2]])

    mae, r1, r2 = tests[ERRORS].mean()
    low, high = interval(week_bootstrap([tests], stat))
    return {"unit": "s", "n": tests["run_id"].nunique(), "value": mae, "low": low[0], "high": high[0],
            "r1": r1, "r2": r2, "note": (
                f"R1 {fmt_num(r1)} s (écart {fmt_num(low[1])} à {fmt_num(high[1])}), "
                f"R2 {fmt_num(r2)} s (écart {fmt_num(low[2])} à {fmt_num(high[2])}), {len(tests)} tests, "
                f"biais moyen {fmt_num((tests['predicted_s'] - tests['actual_s']).mean())} s")}  # fmt: skip


def load_inputs(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame, Progression]:
    """Segments, hard efforts and v1 tables, as used by studies 2 and 2b."""
    efforts = load_efforts(con)
    return fitness.load_segments(con), fitness.hard_vdot(efforts), Progression(efforts, load_runs(con)["date"].max())


def main() -> int:
    with duckdb.connect(str(DB_PATH)) as con:
        seg, hard, v1 = load_inputs(con)
        tests = backtest(seg, hard, v1)
        write_mart(con, "forecast_backtest", tests.drop(columns="week"))

        now = fitness.month_range(seg["local_date"])[-1]
        model = Forecaster(seg, hard, v1, now)
        ahead = pd.DatetimeIndex([now + pd.DateOffset(months=i) for i in range(1, FORECAST_MONTHS + 1)])
        ten = tests[tests["distance_m"] == 10000]
        ten_share = ten["err_s"].mean() / ten["actual_s"].mean() if len(ten) else np.nan

        results, rows = [], []
        for target in TARGETS:
            found = error_summary(tests[tests["distance_m"] == target])
            status = verdict(found["n"], found.get("value"), found.get("r1"), found.get("r2"))
            results.append({"item": f"mae_{target:g}", "label": f"Erreur moyenne sur {dist_label(target)}",
                            "criterion": f"MAE sous R1 et R2, avec au moins {MIN_EFFORTS} efforts",
                            "verdict": status, **found})  # fmt: skip
            validated = status == "validé"
            today = model.times(target, [model.index.iloc[-1]])
            if today is not None:
                margin = found["value"] if validated else ten_share * today[0]
                rows.append((target, now, "estimation du jour", validated, today[0], margin))
            last = model.last_hard(target)
            if found["n"] and not np.isnan(last):
                rows.append((target, now, "dernier effort appuyé", validated, last, found["r2"]))
            future = model.project(target, ahead) if validated else None
            if future is not None:
                rows += [(target, m, "prévision", validated, t, found["value"]) for m, t in zip(ahead, future)]
        table = pd.DataFrame(rows, columns=["distance_m", "month", "kind", "validated", "time_s", "margin_s"])
        table.insert(1, "distance_label", table["distance_m"].map(dist_label))
        table["month"] = table["month"].dt.date
        table["low_s"], table["high_s"] = table["time_s"] - table["margin_s"], table["time_s"] + table["margin_s"]
        write_mart(con, "performance_forecasts", table)
        write_results(con, "2", results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
