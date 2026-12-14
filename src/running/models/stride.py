"""Study 5, exploratory: stride late in long runs, and shoes (docs/etudes/05_foulee_chaussures.md).

Runs recorded by the Garmin watch only. There is no success criterion.

Choices where the study sheet leaves room, written before the first run:
- A long run has 60 minutes or more of recorded time, and it is cut into minutes.
- Stride: log(measure) = run + b x speed + c x last quarter, on the minutes of the first and last quarters.
  c is the change at equal speed, in percent. Minutes under 1.5 m/s are left out.
- Shoes: robust regression of the quality of study 4 on the shoe, log(distance) and mean heart rate.
  The reference is the most used pair. A pair needs at least 5 runs.
"""

import sys

import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm

from running import DB_PATH
from running.features import heart_rate
from running.features.segments import STOP_SPEED_MPS
from running.models.common import fmt_num, interval, week_bootstrap, week_start, write_mart, write_results
from running.models.endurance import LONG_S

MEASURES = {
    "cadence": "Cadence", "step_length_mm": "Longueur de pas", "stance_time_ms": "Temps de contact au sol",
    "vertical_oscillation_mm": "Oscillation verticale", "vertical_ratio": "Ratio vertical", "power_w": "Puissance",
}  # fmt: skip
MIN_SHOE_RUNS = 5
MIN_WEEKS = 10


def quarter_minutes(p: pd.DataFrame) -> pd.DataFrame:
    """Minutes of the first and last quarters of one long run. Empty for a shorter run."""
    step, _ = heart_rate.intervals(p["elapsed_s"], np.zeros(len(p)))
    clock = np.concatenate([[0], np.cumsum(step)])
    if clock[-1] < LONG_S:
        return pd.DataFrame()
    measures = p[list(MEASURES)].where(p[list(MEASURES)] > 0)  # a 0 is a missing measure
    moved = np.append(np.where(step > 0, np.diff(np.maximum.accumulate(p["distance_m"].fillna(0))), 0.0), 0.0)
    minute = measures.assign(minute=(clock // 60).astype(int), moved=moved, step=np.append(step, 0.0))
    out = minute.groupby("minute").agg({**dict.fromkeys(MEASURES, "mean"), "moved": "sum", "step": "sum"})
    out["speed"] = out["moved"] / out["step"].where(out["step"] >= 30)
    share = (out.index + 0.5) * 60 / clock[-1]
    out["last_quarter"] = (share >= 0.75).astype(float)
    return out[((share < 0.25) | (share >= 0.75)) & (out["speed"] >= STOP_SPEED_MPS)].reset_index()


def late_change(minutes: pd.DataFrame, measure: str) -> float:
    """Change of a measure from the first to the last quarter, at equal speed, in percent."""
    data = minutes[["run_id", "speed", "last_quarter", measure]].dropna()
    if len(data) < 10:
        return np.nan
    data = data.assign(y=np.log(data[measure]))
    # Removing the mean of each run is the same as one constant per run.
    centered = data[["y", "speed", "last_quarter"]] - data.groupby("run_id")[["y", "speed", "last_quarter"]].transform("mean")
    coef, *_ = np.linalg.lstsq(centered[["speed", "last_quarter"]].to_numpy(), centered["y"].to_numpy(), rcond=None)
    return float(100 * (np.exp(coef[1]) - 1))


def shoe_effects(runs: pd.DataFrame, shoes: list[str]) -> np.ndarray:
    """Quality of each pair minus the reference pair (the first one), in percent of speed."""
    dummies = [(runs["gear"] == s).astype(float) for s in shoes[1:]]
    x = np.column_stack([np.ones(len(runs)), np.log(runs["distance_km"]), runs["avg_hr"], *dummies])
    if np.linalg.matrix_rank(x) < x.shape[1]:
        return np.full(len(shoes) - 1, np.nan)
    return sm.RLM(runs["quality_pct"].to_numpy(), x, M=sm.robust.norms.HuberT()).fit().params[3:]


def main() -> int:
    with duckdb.connect(str(DB_PATH)) as con:
        points = con.execute(
            f"SELECT p.run_id, r.local_date, p.elapsed_s, p.distance_m, {', '.join('p.' + m for m in MEASURES)} "
            "FROM core.track_points AS p JOIN core.runs AS r USING (run_id) "
            "WHERE r.device <> 'phone' ORDER BY p.run_id, p.point_idx"
        ).df()
        runs = con.execute(
            "SELECT q.run_id, q.local_date, q.quality_pct, q.avg_hr, r.distance_km, r.gear "
            "FROM marts.run_quality AS q JOIN core.runs AS r USING (run_id) WHERE r.device <> 'phone' ORDER BY q.run_id"
        ).df()

        frames = [quarter_minutes(p).assign(run_id=run_id, local_date=day)
                  for (run_id, day), p in points.groupby(["run_id", "local_date"])]  # fmt: skip
        minutes = pd.concat([f for f in frames if len(f)], ignore_index=True)
        minutes["week"] = week_start(minutes["local_date"])
        n_runs = minutes["run_id"].nunique()
        n_weeks = minutes["week"].nunique()
        low, high = interval(week_bootstrap([minutes], lambda s: np.array([late_change(s, m) for m in MEASURES])))
        fragile = f". Intervalle fragile : {n_weeks} semaines seulement" if n_weeks < MIN_WEEKS else ""
        stride = pd.DataFrame({"measure": list(MEASURES), "change_pct": [late_change(minutes, m) for m in MEASURES],
                               "low": low, "high": high, "n_runs": n_runs})  # fmt: skip
        write_mart(con, "stride_late_change", stride)
        results = [
            {"item": f"late_{r.measure}", "label": f"{MEASURES[r.measure]}, dernier quart contre premier", "unit": "%",
             "value": r.change_pct, "low": r.low, "high": r.high, "n": n_runs, "criterion": "aucun",
             "verdict": "exploratoire", "note": f"{n_runs} sorties longues, à vitesse égale{fragile}"}
            for r in stride.itertuples()
        ]  # fmt: skip

        counts = runs["gear"].value_counts()
        shoes = list(counts[counts >= MIN_SHOE_RUNS].index)
        runs = runs[runs["gear"].isin(shoes)].assign(week=lambda d: week_start(d["local_date"]).to_numpy())
        table = pd.DataFrame({"gear": shoes, "n_runs": counts[shoes].to_numpy(), "effect_pct": np.nan,
                              "low": np.nan, "high": np.nan})  # fmt: skip
        if len(shoes) > 1:
            low, high = interval(week_bootstrap([runs], lambda s: shoe_effects(s, shoes)))
            table.loc[1:, ["effect_pct", "low", "high"]] = np.column_stack([shoe_effects(runs, shoes), low, high])
        write_mart(con, "shoe_effects", table)
        by_shoe = runs.groupby("gear")[["distance_km", "avg_hr"]].median()
        mix = " ; ".join(f"{s} : {counts[s]} sorties, {fmt_num(by_shoe.loc[s, 'distance_km'])} km en médiane" for s in shoes)
        results += [
            {"item": f"shoe_{i}", "label": f"Qualité avec {r.gear}, contre {shoes[0]}", "unit": "% de vitesse",
             "value": r.effect_pct, "low": r.low, "high": r.high, "n": len(runs), "criterion": "aucun",
             "verdict": "exploratoire", "note": mix}
            for i, r in enumerate(table.iloc[1:].itertuples(), 1)
        ]  # fmt: skip
        write_results(con, "5", results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
