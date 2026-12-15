"""Study 1: monthly fitness index at equal conditions (docs/etudes/01_forme.md).

log(speed) = heart rate + grade + temperature + elapsed minutes + month effect, on the usable 1 km segments.
The index of a month is the speed predicted at 150 bpm, on flat ground, at 15 C, 20 minutes after the start.

Choices where the study sheet leaves room, written before the first run:
- Elapsed minutes are taken in the middle of the segment. The warm up filter uses its start.
- The first and last 3 months are complete calendar months with an index.
- The best VDOT of a month comes from its hard efforts from 5 to 30 km, the range of the v1 index.
- The usual month to month gap is the median of the absolute changes of the index.
- Intervals come from a bootstrap by week that fits the model again on each resample.
"""

import sys

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from running import DB_PATH
from running.models.common import (
    fmt_num,
    interval,
    load_efforts,
    month_start,
    vdot,
    week_bootstrap,
    week_start,
    write_mart,
    write_results,
)
from running.models.endurance import WARMUP_S

REFERENCE = {"avg_hr": 150.0, "grade": 0.0, "temperature_c": 15.0, "minutes": 20.0}
MIN_SPEARMAN = 0.5
SWITCH_WINDOW = pd.Timedelta(weeks=4)


def load_segments(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Usable segments of study 1, with their week and month."""
    seg = con.execute(
        "SELECT run_id, km_index, local_date, device, speed_mps, avg_hr, grade, temperature_c, "
        "(start_elapsed_s + end_elapsed_s) / 120 AS minutes FROM core.segments_1km "
        "WHERE hr_usable AND NOT has_stop AND start_elapsed_s >= ? "
        "AND grade IS NOT NULL AND temperature_c IS NOT NULL ORDER BY run_id, km_index",
        [WARMUP_S],
    ).df()
    return seg.assign(week=week_start(seg["local_date"]), month=month_start(seg["local_date"]))


def conditions(seg: pd.DataFrame) -> np.ndarray:
    """Conditions of each segment, minus the reference ones."""
    return np.column_stack([seg[c].to_numpy(dtype=float) - ref for c, ref in REFERENCE.items()])


def fit(seg: pd.DataFrame, months: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    """Coefficients of the conditions, then log index of each month. NaN for a month without data."""
    x = conditions(seg)
    dummies = seg["month"].to_numpy()[:, None] == months.to_numpy()[None, :]
    present = dummies.any(axis=0)
    design = np.column_stack([x, dummies[:, present].astype(float)])
    coef, *_ = np.linalg.lstsq(design, np.log(seg["speed_mps"].to_numpy()), rcond=None)
    index = np.full(len(months), np.nan)
    index[present] = coef[x.shape[1] :]
    return coef[: x.shape[1]], index


def month_range(dates) -> pd.DatetimeIndex:
    months = month_start(dates)
    return pd.date_range(months.min(), months.max(), freq="MS")


def hard_vdot(efforts: pd.DataFrame) -> pd.DataFrame:
    """Hard efforts from 5 to 30 km with their VDOT, week and month."""
    hard = efforts[efforts["is_hard"] & efforts["target_m"].between(5000, 30000)].copy()
    hard["vdot"] = vdot(hard["target_m"], hard["time_s"])
    return hard.assign(week=week_start(hard["date"]), month=month_start(hard["date"]))


def correlation(index: np.ndarray, months: pd.DatetimeIndex, hard: pd.DataFrame) -> tuple[float, int]:
    """Spearman between the index and the best VDOT, on the months that have both."""
    both = pd.DataFrame({"index": index, "vdot": hard.groupby("month")["vdot"].max().reindex(months).to_numpy()}).dropna()
    if len(both) < 4:
        return np.nan, len(both)
    return float(spearmanr(both["index"], both["vdot"]).statistic), len(both)


def switch_gap(seg: pd.DataFrame, coef: np.ndarray) -> tuple[float, int, int]:
    """Change of the log index between the last 4 weeks of the phone and the first 4 of the watch."""
    adjusted = np.log(seg["speed_mps"].to_numpy()) - conditions(seg) @ coef
    day = pd.to_datetime(seg["local_date"])
    phone = seg["device"] == "phone"
    before = (phone & (day > day[phone].max() - SWITCH_WINDOW)).to_numpy()
    after = (~phone & (day < day[~phone].min() + SWITCH_WINDOW)).to_numpy()
    if not before.any() or not after.any():
        return np.nan, int(before.sum()), int(after.sum())
    return float(adjusted[after].mean() - adjusted[before].mean()), int(before.sum()), int(after.sum())


def pace(log_speed):
    """Seconds per km."""
    return 1000 / np.exp(log_speed)


def main() -> int:
    with duckdb.connect(str(DB_PATH)) as con:
        seg = load_segments(con)
        hard = hard_vdot(load_efforts(con))
        first_day, last_day = con.execute("SELECT min(local_date), max(local_date) FROM core.runs").fetchall()[0]
        vo2max = con.execute("SELECT count(vo2max), min(vo2max), max(vo2max) FROM core.runs").fetchall()[0]

        months = month_range(seg["local_date"])
        coef, index = fit(seg, months)
        complete = (months >= pd.Timestamp(first_day)) & (months < pd.Timestamp(last_day).to_period("M").to_timestamp())
        known = np.flatnonzero(complete & ~np.isnan(index))
        first3, last3 = known[:3], known[-3:]

        def progress(ix: np.ndarray) -> float:
            return 100 * (np.exp(ix[last3].mean() - ix[first3].mean()) - 1)

        def stat(s: pd.DataFrame, h: pd.DataFrame) -> np.ndarray:
            c, ix = fit(s, months)
            return np.array([*ix, *c, progress(ix), correlation(ix, months, h)[0], switch_gap(s, c)[0]])

        low, high = interval(week_bootstrap([seg, hard], stat))
        m, k = len(months), len(coef)

        counts = seg.groupby("month").agg(n_segments=("run_id", "size"), n_runs=("run_id", "nunique")).reindex(months)
        write_mart(con, "fitness_index", pd.DataFrame({
            "month": months.date, "pace_s_per_km": pace(index),
            # A higher speed is a lower pace, so the bounds swap.
            "low_s_per_km": pace(high[:m]), "high_s_per_km": pace(low[:m]),
            "n_segments": counts["n_segments"].fillna(0).astype(int).to_numpy(),
            "n_runs": counts["n_runs"].fillna(0).astype(int).to_numpy(),
            "best_hard_vdot": hard.groupby("month")["vdot"].max().reindex(months).to_numpy(),
            "is_complete": complete,
        }))  # fmt: skip
        write_mart(con, "fitness_model", pd.DataFrame({
            "term": list(REFERENCE), "coef_log_speed": coef, "low": low[m : m + k], "high": high[m : m + k],
        }))  # fmt: skip

        gain = progress(index)
        rho, n_months = correlation(index, months, hard)
        gap, n_before, n_after = switch_gap(seg, coef)
        usual = float(np.median(np.abs(np.diff(index[~np.isnan(index)]))))
        broken = abs(gap) > 2 * usual

        def span(ix) -> str:
            return f"{months[ix[0]]:%m/%Y} à {months[ix[-1]]:%m/%Y} : {pace(index[ix].mean()):.0f} s/km"

        write_results(con, "1", [
            {"item": "index_validity", "label": "Corrélation entre l'indice et le meilleur VDOT du mois", "unit": "rho",
             "value": rho, "low": low[m + k + 1], "high": high[m + k + 1], "n": n_months,
             "criterion": "Spearman >= 0,5", "verdict": "validé" if rho >= MIN_SPEARMAN else "non validé",
             "note": f"{n_months} mois avec un effort appuyé"},
            {"item": "progress", "label": "Gain de vitesse, 3 derniers mois complets contre 3 premiers", "unit": "%",
             "value": gain, "low": low[m + k], "high": high[m + k], "n": len(seg),
             "criterion": "gain > 0, intervalle sans zéro",
             "verdict": "progression" if low[m + k] > 0 else "progression non démontrée",
             "note": f"{span(first3)}, {span(last3)}"},
            {"item": "device_switch", "label": "Écart d'indice au passage de l'Apple Watch SE 3 à la montre Garmin", "unit": "%",
             "value": 100 * gap, "low": 100 * low[m + k + 2], "high": 100 * high[m + k + 2], "n": n_before + n_after,
             "criterion": "signalé si plus de 2 fois l'écart mensuel habituel",
             "verdict": "rupture possible due au capteur" if broken else "pas de rupture",
             "note": f"écart mensuel habituel {fmt_num(100 * usual)} %, {n_before} segments avant et {n_after} après"},
            {"item": "garmin_vo2max", "label": "VO2 max Garmin, pour information", "n": vo2max[0],
             "verdict": "information", "note": f"de {fmt_num(vo2max[1], 0)} à {fmt_num(vo2max[2], 0)}"},
        ])  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
