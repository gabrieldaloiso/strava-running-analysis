"""Split a run into consecutive 1 km segments."""

import numpy as np
import pandas as pd

from running.features import heart_rate

SEGMENT_M = 1000
STOP_SPEED_MPS = 1.5

COLUMNS = [
    "km_index", "start_elapsed_s", "end_elapsed_s", "duration_s", "speed_mps",
    "avg_hr", "hr_coverage", "hr_usable", "grade", "has_stop",
]  # fmt: skip


def split_km(t_s, distance_m, altitude_m, hr) -> pd.DataFrame:
    """One row per full kilometer. A segment runs from the first point at k km to the first point at k+1 km.

    avg_hr is the time weighted mean. hr_usable is true when heart rate covers 80 % of the recorded duration.
    grade is the altitude change over the segment divided by its length.
    has_stop is true when the mean speed is under 1.5 m/s.
    """
    t = np.asarray(t_s, dtype=float)
    # Distance can step back by a few cm on some devices. Segments need it non decreasing.
    d = np.maximum.accumulate(np.nan_to_num(np.asarray(distance_m, dtype=float)))
    alt = np.asarray(altitude_m, dtype=float)
    hr = np.asarray(hr, dtype=float)
    n = int(d[-1] // SEGMENT_M) if len(d) else 0
    idx = np.searchsorted(d, np.arange(n + 1) * SEGMENT_M, side="left")
    rows = []
    for k in range(n):
        i0, i1 = idx[k], idx[k + 1]
        duration = t[i1] - t[i0]
        seg_t, seg_hr = t[i0:i1 + 1], hr[i0:i1 + 1]
        covered = heart_rate.coverage(seg_t, seg_hr)
        rows.append({
            "km_index": k,
            "start_elapsed_s": t[i0],
            "end_elapsed_s": t[i1],
            "duration_s": duration,
            "speed_mps": SEGMENT_M / duration if duration > 0 else np.nan,
            "avg_hr": heart_rate.mean_hr(seg_t, seg_hr),
            "hr_coverage": covered,
            "hr_usable": covered >= heart_rate.USABLE_SHARE,
            "grade": (alt[i1] - alt[i0]) / SEGMENT_M,
            "has_stop": bool(duration <= 0 or SEGMENT_M / duration < STOP_SPEED_MPS),
        })
    return pd.DataFrame(rows, columns=COLUMNS)
