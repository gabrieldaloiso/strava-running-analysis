"""Heart rate interpolation, Banister TRIMP and the fitness and fatigue model.

The rules come from the amendment in docs/etudes/README.md.
Duration always means recorded time. Two points more than MAX_GAP_S apart are a pause,
and a pause counts neither in the total duration nor in the covered one.
"""

import numpy as np
import pandas as pd

MAX_GAP_S = 30
# A segment, or half a run, is usable when heart rate covers this share of its duration.
USABLE_SHARE = 0.8
# Under this share, the TRIMP of a run is estimated from duration and speed.
MIN_TRIMP_SHARE = 0.5


def interpolate(t_s: np.ndarray, hr: np.ndarray, max_gap_s: float = MAX_GAP_S) -> np.ndarray:
    """Linear interpolation between two samples at most max_gap_s apart. Longer gaps stay empty."""
    t = np.asarray(t_s, dtype=float)
    hr = np.asarray(hr, dtype=float)
    known = np.flatnonzero(~np.isnan(hr))
    if len(known) < 2:
        return hr.copy()
    inside = np.interp(t, t[known], hr[known], left=np.nan, right=np.nan)
    # Index of the samples around each point.
    after = np.searchsorted(known, np.arange(len(t)), side="left").clip(1, len(known) - 1)
    gap = t[known[after]] - t[known[after - 1]]
    return np.where(~np.isnan(hr), hr, np.where(gap <= max_gap_s, inside, np.nan))


def intervals(t_s: np.ndarray, hr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Recorded seconds between consecutive points, and the mean heart rate of each interval.

    A pause lasts 0 s. The heart rate is NaN when one of the two points has none.
    """
    step = np.diff(np.asarray(t_s, dtype=float))
    hr = np.asarray(hr, dtype=float)
    return np.where(step <= MAX_GAP_S, step, 0.0), (hr[:-1] + hr[1:]) / 2


def coverage(t_s: np.ndarray, hr: np.ndarray) -> float:
    """Share of the recorded duration with a heart rate."""
    step, mid = intervals(t_s, hr)
    return float(step[~np.isnan(mid)].sum() / step.sum()) if step.sum() > 0 else 0.0


def mean_hr(t_s: np.ndarray, hr: np.ndarray) -> float:
    """Time weighted mean heart rate over the covered duration."""
    step, mid = intervals(t_s, hr)
    known = ~np.isnan(mid)
    return float((step[known] * mid[known]).sum() / step[known].sum()) if step[known].sum() > 0 else np.nan


def trimp(t_s: np.ndarray, hr: np.ndarray, hr_rest: float, hr_max: float) -> float:
    """Banister TRIMP summed over the covered intervals: minutes x r x 0.64 x e^(1.92 r).

    r is the heart rate reserve share, clipped to [0, 1]. Intervals without heart rate add nothing.
    """
    step, mid = intervals(t_s, hr)
    r = np.clip((mid - hr_rest) / (hr_max - hr_rest), 0, 1)
    return float(np.nansum(step / 60 * r * 0.64 * np.exp(1.92 * r)))


def scale_trimp(load: float, covered: float) -> float:
    """TRIMP of the whole run from the covered part. NaN under MIN_TRIMP_SHARE, where it is estimated."""
    return load / covered if covered >= MIN_TRIMP_SHARE else np.nan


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
