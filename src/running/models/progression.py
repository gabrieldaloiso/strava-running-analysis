"""Parts of the v1 projections still used by studies 2 and 2b: plateau curve, record to date and calibration."""

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

from running.models.common import SEMI_M, time_from_vdot, vdot

TARGETS = [5000, 10000, SEMI_M]
INDEX_MIN_M, INDEX_MAX_M = 5000, 30000
FORECAST_MONTHS = 3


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

    def __init__(self, efforts: pd.DataFrame, latest) -> None:
        eff = efforts[efforts["target_m"].between(INDEX_MIN_M, INDEX_MAX_M)].copy()
        eff["month"] = pd.to_datetime(eff["date"]).dt.to_period("M").dt.to_timestamp()
        eff["vdot"] = vdot(eff["target_m"], eff["time_s"])
        self.efforts = eff
        self.months = pd.date_range(eff["month"].min(), pd.Timestamp(latest).to_period("M").to_timestamp(), freq="MS")
        self.month_best = eff.loc[eff.groupby(["target_m", "month"])["time_s"].idxmin()]
        self.month_vdot = eff.groupby("month")["vdot"].max().reindex(self.months)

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
