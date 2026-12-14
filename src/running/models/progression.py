"""Record projections of v1 for 5 km, 10 km and the half marathon.

The fitness index is the running maximum of the best monthly VDOT (reliable efforts from 5 to 30 km).
It is projected with a plateau curve, then turned into a time with a calibration factor per distance.
A distance is published only when its rolling backtest beats the naive rule "the record does not move".
The interval is the projection plus or minus the backtest MAE, capped at the current record.
It is an empirical margin, not a confidence interval.
"""

import sys

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

from running import DB_PATH, EXPORTS
from running.models.common import SEMI_M, load_efforts, load_runs, rolling_origins, time_from_vdot, vdot, write_mart

TARGETS = [5000, 10000, SEMI_M]
INDEX_MIN_M, INDEX_MAX_M = 5000, 30000
FORECAST_MONTHS = 3
COLUMNS = [
    "distance_m", "month", "kind", "time_s", "low_s", "high_s", "method",
    "validated", "mae_s", "baseline_mae_s", "n_backtest",
]  # fmt: skip


def plateau(x, a, b, c):
    """Curve that moves fast at first, then levels off towards a."""
    return a + b * np.exp(-c * x)


def fit_plateau(days: np.ndarray, values: np.ndarray) -> np.ndarray | None:
    """Parameters of a plateau that rises to a ceiling. None with fewer than 4 points or without a fit."""
    if len(values) < 4:
        return None
    guess = (values.max() * 1.05, values.min() - values.max() - 1e-3, 0.005)
    bounds = ([0, -np.inf, 1e-4], [np.inf, 0, 0.1])
    try:
        return curve_fit(plateau, days, values, p0=guess, bounds=bounds, maxfev=50000)[0]
    except (RuntimeError, ValueError):
        return None


class Progression:
    """Monthly tables of the reliable efforts. Every method uses data up to a given month only."""

    def __init__(self, efforts: pd.DataFrame, start: pd.Timestamp, latest) -> None:
        self.start = start
        eff = efforts[efforts["target_m"].between(INDEX_MIN_M, INDEX_MAX_M)].copy()
        eff["month"] = pd.to_datetime(eff["date"]).dt.to_period("M").dt.to_timestamp()
        eff["vdot"] = vdot(eff["target_m"], eff["time_s"])
        self.efforts = eff
        self.months = pd.date_range(eff["month"].min(), pd.Timestamp(latest).to_period("M").to_timestamp(), freq="MS")
        self.month_best = eff.loc[eff.groupby(["target_m", "month"])["time_s"].idxmin()]
        self.month_vdot = eff.groupby("month")["vdot"].max().reindex(self.months)
        self.index = self.month_vdot.cummax().ffill()

    def record_at(self, target_m: float, month: pd.Timestamp) -> float:
        """Record to date of one distance at the end of a month."""
        eff = self.efforts
        times = eff.loc[(eff["target_m"] == target_m) & (eff["month"] <= month), "time_s"]
        return times.min() if len(times) else np.nan

    def calibration(self, target_m: float, upto: pd.Timestamp) -> float | None:
        """Median of actual best time over VDOT equivalent time, on the past months where the distance was run."""
        rows = self.month_best[(self.month_best["target_m"] == target_m) & (self.month_best["month"] <= upto)]
        if rows.empty:
            return None
        equivalent = [time_from_vdot(target_m, v) for v in self.month_vdot.loc[rows["month"]]]
        return float(np.median(rows["time_s"].to_numpy() / np.array(equivalent)))

    def project(self, target_m: float, origin: pd.Timestamp, months) -> np.ndarray | None:
        """Projected record to date for the given months. Never slower than the current record."""
        past = self.index.loc[:origin].dropna()
        params = fit_plateau((past.index - self.start).days.to_numpy(), past.to_numpy())
        factor = self.calibration(target_m, origin)
        record = self.record_at(target_m, origin)
        if params is None or factor is None or np.isnan(record):
            return None
        days = (pd.DatetimeIndex(months) - self.start).days.to_numpy()
        converted = np.array([time_from_vdot(target_m, v) for v in plateau(days, *params)]) * factor
        return np.minimum(record, converted)

    def backtest(self) -> pd.DataFrame:
        """Absolute error of the method and of the naive rule, for each origin, distance and horizon."""
        rows = []
        for origin, future in rolling_origins(self.months):
            for target in TARGETS:
                predicted = self.project(target, origin, list(future.values()))
                if predicted is None:
                    continue
                record = self.record_at(target, origin)
                for (h, month), p in zip(future.items(), predicted):
                    actual = self.record_at(target, month)
                    rows.append({"distance_m": target, "horizon": h, "origin": origin, "predicted_s": p,
                                 "err_s": abs(p - actual), "err_base_s": abs(record - actual)})  # fmt: skip
        return pd.DataFrame(rows, columns=["distance_m", "horizon", "origin", "predicted_s", "err_s", "err_base_s"])


def forecasts(efforts: pd.DataFrame, start: pd.Timestamp, latest) -> pd.DataFrame:
    """Past records of each distance, then the projections of the validated distances."""
    model = Progression(efforts, start, latest)
    errors = model.backtest().groupby("distance_m")
    now = model.months[-1]
    ahead = pd.DatetimeIndex([now + pd.DateOffset(months=i) for i in range(1, FORECAST_MONTHS + 1)])
    rows = []
    for target in TARGETS:
        n = len(errors.get_group(target)) if target in errors.groups else 0
        mae = errors.get_group(target)["err_s"].mean() if n else np.nan
        base = errors.get_group(target)["err_base_s"].mean() if n else np.nan
        # A baseline without any error means a record that never moved. Nothing can be validated then.
        predicted = model.project(target, now, ahead) if n and base > 0 and mae < base else None
        common = {"distance_m": target, "validated": "false" if predicted is None else "true",
                  "mae_s": round(mae, 1), "baseline_mae_s": round(base, 1), "n_backtest": n}  # fmt: skip
        for month in model.months:
            actual = model.record_at(target, month)
            if not np.isnan(actual):
                rows.append({**common, "month": f"{month:%Y-%m}", "kind": "actual", "time_s": actual, "method": ""})
        if predicted is not None:
            record = model.record_at(target, now)
            for month, t in zip(ahead, predicted):
                rows.append({**common, "month": f"{month:%Y-%m}", "kind": "forecast", "time_s": round(t),
                             "low_s": round(t - mae), "high_s": round(min(t + mae, record)),
                             "method": "fitness_index"})  # fmt: skip
    return pd.DataFrame(rows).reindex(columns=COLUMNS)


def first_month(con: duckdb.DuckDBPyConnection) -> pd.Timestamp:
    """Day 0 of the plateau curve: first month with an effort, reliable or not."""
    return pd.Timestamp(con.execute("SELECT min(month) FROM marts.monthly_best").fetchall()[0][0])


def main() -> int:
    with duckdb.connect(str(DB_PATH)) as con:
        table = forecasts(load_efforts(con), first_month(con), load_runs(con)["date"].max())
        write_mart(con, "progression_forecasts", table)
    table.to_csv(EXPORTS / "progression_forecasts.csv", index=False)
    for r in table.drop_duplicates("distance_m").itertuples():
        print(f"{r.distance_m:g} m: validated {r.validated}, MAE {r.mae_s} s against {r.baseline_mae_s} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
