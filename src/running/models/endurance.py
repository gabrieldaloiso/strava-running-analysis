"""Endurance: personal fatigue exponent and heart rate decoupling (docs/etudes/03_endurance.md)."""

import numpy as np
import pandas as pd

from running.features import heart_rate

WARMUP_S = 600


def fatigue_exponent(efforts: pd.DataFrame) -> float:
    """Slope k of log(time) = a + k log(distance) on the hard efforts."""
    hard = efforts[efforts["is_hard"]]
    if hard["target_m"].nunique() < 2:
        return np.nan
    return float(np.polyfit(np.log(hard["target_m"]), np.log(hard["time_s"]), 1)[0])


def decoupling(t_s, distance_m, hr) -> float:
    """Loss of speed per heart beat between the two halves of a run, in percent. Positive is a drift.

    The first 10 minutes are left out. The halves have the same recorded duration.
    NaN when heart rate covers less than 80 % of one half.
    """
    t = np.asarray(t_s, dtype=float)
    d = np.maximum.accumulate(np.nan_to_num(np.asarray(distance_m, dtype=float)))
    hr = np.asarray(hr, dtype=float)
    keep = t - t[0] >= WARMUP_S
    t, d, hr = t[keep], d[keep], hr[keep]
    if len(t) < 3:
        return np.nan
    step, _ = heart_rate.intervals(t, hr)
    clock = np.concatenate([[0], np.cumsum(step)])
    middle = int(np.searchsorted(clock, clock[-1] / 2))
    moved = np.where(step > 0, np.diff(d), 0.0)  # distance covered during a pause does not count
    ratios = []
    for a, b in ((0, middle), (middle, len(t) - 1)):
        half_t, half_hr = t[a : b + 1], hr[a : b + 1]
        if step[a:b].sum() <= 0 or heart_rate.coverage(half_t, half_hr) < heart_rate.USABLE_SHARE:
            return np.nan
        ratios.append(moved[a:b].sum() / step[a:b].sum() / heart_rate.mean_hr(half_t, half_hr))
    return float(100 * (ratios[0] - ratios[1]) / ratios[0])
