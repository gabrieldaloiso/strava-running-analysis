"""Study 3: what limits the long distances (docs/etudes/03_endurance.md).

Personal fatigue exponent, heart rate decoupling on long steady runs, and intensity split.

Choices where the study sheet leaves room, written before the first run:
- A long run has 60 minutes or more of recorded time.
- The speed variation is the standard deviation over the mean of the 1 km segment speeds after the warm up.
- The last 3 months are the 3 months up to the latest run, not calendar months.
- The drift trend is the slope of a least squares line over time, in points per month.
- The intensity split uses the interpolated heart rate, over the covered time only.
"""

import sys

import duckdb
import numpy as np
import pandas as pd

from running import DB_PATH, athlete
from running.features import heart_rate
from running.models.common import (
    fmt_num,
    interval,
    load_efforts,
    month_start,
    week_bootstrap,
    week_start,
    write_mart,
    write_results,
)

WARMUP_S = 600
LONG_S = 3600
MAX_VARIATION = 0.15
STANDARD_EXPONENT = 1.06
MAX_DRIFT = 5.0
BENCHMARK_EASY = 80
DAYS_PER_MONTH = 30.4375
# Display only, in share of the max heart rate.
DISPLAY_ZONES = (0.5, 0.6, 0.7, 0.8, 0.9)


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


def zone_seconds(t_s, hr, floors: list[float]) -> np.ndarray:
    """Covered seconds under the first floor, then in each zone. A zone starts at its floor."""
    step, mid = heart_rate.intervals(t_s, hr)
    known = ~np.isnan(mid)
    return np.bincount(np.searchsorted(floors, mid[known], side="right"), step[known], len(floors) + 1)


def long_runs(con: duckdb.DuckDBPyConnection, points: pd.DataFrame) -> pd.DataFrame:
    """Every long run with its speed variation and its drift. is_steady tells which ones count."""
    variation = con.execute(
        "SELECT run_id, stddev_samp(speed_mps) / avg(speed_mps) AS variation FROM core.segments_1km "
        "WHERE start_elapsed_s >= ? GROUP BY run_id", [WARMUP_S]
    ).df()  # fmt: skip
    rows = []
    for (run_id, day, device), p in points.groupby(["run_id", "local_date", "device"]):
        t, hr = p["elapsed_s"].to_numpy(), p["heart_rate_filled"].to_numpy()
        duration = heart_rate.intervals(t, hr)[0].sum()
        if duration >= LONG_S:
            drift = decoupling(t, p["distance_m"], hr)
            rows.append({"run_id": run_id, "local_date": day, "device": device, "duration_s": duration, "drift_pct": drift})
    out = pd.DataFrame(rows).merge(variation, on="run_id", how="left").sort_values("local_date")
    out["is_steady"] = out["variation"] < MAX_VARIATION
    return out.assign(week=week_start(out["local_date"]).to_numpy()).reset_index(drop=True)


def drift_slope(runs: pd.DataFrame) -> float:
    """Change of the drift in points per month."""
    if runs["local_date"].nunique() < 3:
        return np.nan
    days = (pd.to_datetime(runs["local_date"]) - pd.Timestamp("2025-09-01")).dt.days
    return float(np.polyfit(days / DAYS_PER_MONTH, runs["drift_pct"], 1)[0])


def main() -> int:
    body = athlete.load()
    with duckdb.connect(str(DB_PATH)) as con:
        points = con.execute(
            "SELECT p.run_id, p.elapsed_s, p.distance_m, p.heart_rate_filled, r.local_date, r.device "
            "FROM core.track_points AS p JOIN core.runs AS r USING (run_id) ORDER BY p.run_id, p.point_idx"
        ).df()
        latest = points["local_date"].max()

        # 1. Fatigue exponent
        efforts = load_efforts(con)
        hard = efforts[efforts["is_hard"]]
        hard = hard.assign(week=week_start(hard["date"]))
        k = fatigue_exponent(hard)
        k_low, k_high = (b[0] for b in interval(week_bootstrap([hard], fatigue_exponent)))

        # 2. Drift
        runs = long_runs(con, points)
        write_mart(con, "long_run_drift", runs.drop(columns="week"))
        used = runs[runs["is_steady"] & runs["drift_pct"].notna()]
        recent = used[pd.to_datetime(used["local_date"]) > latest - pd.DateOffset(months=3)]
        drift = recent["drift_pct"].median()
        d_low, d_high = (
            (b[0] for b in interval(week_bootstrap([recent], lambda s: s["drift_pct"].median())))
            if len(recent) else (np.nan, np.nan)
        )  # fmt: skip
        slope = drift_slope(used)
        s_low, s_high = (b[0] for b in interval(week_bootstrap([used], drift_slope)))

        # 3. Intensity split
        seiler = [body.easy_below * body.hr_max, body.hard_above * body.hr_max]
        display = [z * body.hr_max for z in DISPLAY_ZONES]
        names = ["easy", "moderate", "hard", "display_under_z1", *(f"display_z{i}" for i in range(1, 6))]
        rows = []
        for (_, day), p in points.groupby(["run_id", "local_date"]):
            t, hr = p["elapsed_s"].to_numpy(), p["heart_rate_filled"].to_numpy()
            rows.append([day, *zone_seconds(t, hr, seiler), *zone_seconds(t, hr, display)])
        zones = pd.DataFrame(rows, columns=["day", *names])
        zones = zones.assign(week=week_start(zones["day"]), month=month_start(zones["day"]))

        def shares(z: pd.DataFrame) -> np.ndarray:
            total = z[names[:3]].sum().to_numpy()
            return 100 * total / total.sum() if total.sum() else np.full(3, np.nan)

        monthly = zones.groupby("month")[names].sum()
        covered = monthly[names[:3]].sum(axis=1)
        monthly = monthly.div(covered.where(covered > 0), axis=0).mul(100).add_suffix("_pct")
        monthly.insert(0, "covered_h", covered / 3600)
        write_mart(con, "intensity_monthly", monthly.reset_index().assign(month=lambda d: d["month"].dt.date))
        last = zones[zones["day"] > latest - pd.DateOffset(months=3)]
        split, last_split = shares(zones), shares(last)
        z_low, z_high = interval(week_bootstrap([zones], shares))

        by_exponent, by_drift = k_low > STANDARD_EXPONENT, drift > MAX_DRIFT
        reasons = [r for r, true in (("exposant", by_exponent), ("dérive", by_drift)) if true]
        write_results(con, "3", [
            {"item": "fatigue_exponent", "label": "Exposant de fatigue personnel", "unit": "k",
             "value": k, "low": k_low, "high": k_high, "n": len(hard), "criterion": "borne basse > 1,06",
             "verdict": "condition remplie" if by_exponent else "condition non remplie",
             "note": f"{len(hard)} efforts appuyés sur {hard['run_id'].nunique()} sorties"},
            {"item": "recent_drift", "label": "Dérive médiane des sorties longues, 3 derniers mois", "unit": "%",
             "value": drift, "low": d_low, "high": d_high, "n": len(recent), "criterion": "médiane > 5 %",
             "verdict": "aucune sortie" if recent.empty else "condition remplie" if by_drift else "condition non remplie",
             "note": f"{len(recent)} sorties longues et régulières"},
            {"item": "endurance_limits", "label": "L'endurance est mon facteur limitant", "n": len(hard) + len(recent),
             "criterion": "au moins une des deux conditions", "verdict": "oui" if reasons else "non démontré",
             "note": ", ".join(reasons) or "aucune condition remplie"},
            {"item": "drift_trend", "label": "Évolution de la dérive", "unit": "points par mois",
             "value": slope, "low": s_low, "high": s_high, "n": len(used),
             "criterion": "pente négative, intervalle sans zéro",
             "verdict": "l'endurance progresse" if s_high < 0 else "progression non démontrée",
             "note": f"{len(used)} sorties sur {len(runs)} longues, dont {(used['device'] == 'phone').sum()} avec l'Apple Watch SE 3"},
            {"item": "easy_share", "label": "Part du temps en facile", "unit": "%",
             "value": split[0], "low": z_low[0], "high": z_high[0], "n": len(zones),
             "criterion": f"aucun, repère {BENCHMARK_EASY} %", "verdict": "descriptif",
             "note": f"modéré {fmt_num(split[1])} %, intense {fmt_num(split[2])} %. 3 derniers mois : "
                     f"{' / '.join(fmt_num(s) for s in last_split)} %"},
        ])  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
