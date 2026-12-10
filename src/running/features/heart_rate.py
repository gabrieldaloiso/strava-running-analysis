"""Heart rate fill, Banister TRIMP and the fitness and fatigue model."""

import numpy as np
import pandas as pd

MAX_GAP_S = 10
USABLE_SHARE = 0.8
# A point counts for TRIMP at most this long, so a pause adds no load.
MAX_STEP_S = 10


def fill(t_s: np.ndarray, hr: np.ndarray, max_gap_s: float = MAX_GAP_S) -> np.ndarray:
    """Forward fill heart rate for at most max_gap_s seconds after the last sample."""
    t_s = np.asarray(t_s, dtype=float)
    hr = np.asarray(hr, dtype=float)
    has = ~np.isnan(hr)
    last_t = pd.Series(np.where(has, t_s, np.nan)).ffill().to_numpy()
    filled = pd.Series(hr).ffill().to_numpy()
    return np.where(t_s - last_t <= max_gap_s, filled, np.nan)


def coverage(hr_filled: np.ndarray) -> float:
    """Share of points with a heart rate."""
    hr_filled = np.asarray(hr_filled, dtype=float)
    return float((~np.isnan(hr_filled)).mean()) if len(hr_filled) else 0.0


def trimp(t_s: np.ndarray, hr_filled: np.ndarray, hr_rest: float, hr_max: float) -> float:
    """Banister TRIMP summed point by point: minutes x r x 0.64 x e^(1.92 r).

    r is the heart rate reserve share, clipped to [0, 1]. Each point lasts until the next one,
    at most MAX_STEP_S. Points without heart rate add nothing.
    """
    t_s = np.asarray(t_s, dtype=float)
    hr = np.asarray(hr_filled, dtype=float)
    step = np.clip(np.diff(t_s, append=t_s[-1]), 0, MAX_STEP_S)
    r = np.clip((hr - hr_rest) / (hr_max - hr_rest), 0, 1)
    load = step / 60 * r * 0.64 * np.exp(1.92 * r)
    return float(np.nansum(load))


def fit_trimp_model(minutes: np.ndarray, speed_mps: np.ndarray, load: np.ndarray) -> np.ndarray:
    """Least squares fit of log(TRIMP) = a + b log(minutes) + c log(speed). Returns (a, b, c)."""
    x = np.column_stack([np.ones(len(minutes)), np.log(minutes), np.log(speed_mps)])
    coef, *_ = np.linalg.lstsq(x, np.log(load), rcond=None)
    return coef


def predict_trimp(coef: np.ndarray, minutes: np.ndarray, speed_mps: np.ndarray) -> np.ndarray:
    return np.exp(coef[0] + coef[1] * np.log(minutes) + coef[2] * np.log(speed_mps))


def fitness_fatigue(load: pd.Series, ctl_days: int = 42, atl_days: int = 7) -> pd.DataFrame:
    """Banister model on a daily load with no missing day.

    ctl and atl are exponential averages updated at the end of each day, from 0.
    tsb = ctl - atl. acwr = load of the last 7 days / (load of the last 28 days / 4).
    """
    ctl = np.zeros(len(load))
    atl = np.zeros(len(load))
    c = a = 0.0
    for i, x in enumerate(load.to_numpy(dtype=float)):
        c += (x - c) / ctl_days
        a += (x - a) / atl_days
        ctl[i], atl[i] = c, a
    acute = load.rolling(7, min_periods=1).sum()
    chronic = load.rolling(28, min_periods=1).sum() / 4
    out = pd.DataFrame({"ctl": ctl, "atl": atl}, index=load.index)
    out["tsb"] = out["ctl"] - out["atl"]
    out["acwr"] = (acute / chronic).where(chronic > 0)
    return out
