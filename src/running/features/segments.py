"""Split a run into consecutive 1 km segments."""

import numpy as np
import pandas as pd

SEGMENT_M = 1000
STOP_SPEED_MPS = 1.5

COLUMNS = [
    "km_index", "start_elapsed_s", "end_elapsed_s", "duration_s", "speed_mps",
    "avg_hr", "hr_coverage", "grade", "has_stop",
]  # fmt: skip


def split_km(t_s, distance_m, altitude_m, hr_filled) -> pd.DataFrame:
    """One row per full kilometer. A segment runs from the first point at k km to the first point at k+1 km.

    grade is the altitude change over the segment divided by its length.
    has_stop is true when the mean speed is under 1.5 m/s.
    """
    t = np.asarray(t_s, dtype=float)
    # Distance can step back by a few cm on some devices. Segments need it non decreasing.
    d = np.maximum.accumulate(np.nan_to_num(np.asarray(distance_m, dtype=float)))
    alt = np.asarray(altitude_m, dtype=float)
    hr = np.asarray(hr_filled, dtype=float)
    n = int(d[-1] // SEGMENT_M) if len(d) else 0
    idx = np.searchsorted(d, np.arange(n + 1) * SEGMENT_M, side="left")
    rows = []
    for k in range(n):
        i0, i1 = idx[k], idx[k + 1]
        duration = t[i1] - t[i0]
        seg_hr = hr[i0:i1]
        rows.append({
            "km_index": k,
            "start_elapsed_s": t[i0],
            "end_elapsed_s": t[i1],
            "duration_s": duration,
            "speed_mps": SEGMENT_M / duration if duration > 0 else np.nan,
            "avg_hr": np.nanmean(seg_hr) if np.isfinite(seg_hr).any() else np.nan,
            "hr_coverage": float(np.isfinite(seg_hr).mean()) if len(seg_hr) else 0.0,
            "grade": (alt[i1] - alt[i0]) / SEGMENT_M,
            "has_stop": bool(duration <= 0 or SEGMENT_M / duration < STOP_SPEED_MPS),
        })
    return pd.DataFrame(rows, columns=COLUMNS)
