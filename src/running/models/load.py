"""Study 4: do fatigue and rest change the quality of a run (docs/etudes/04_charge_recuperation.md).

The quality of a run is the gap between its real speed and the speed predicted by the model of study 1
in the same conditions, in percent. The month effect is part of that model, so quality is measured
against the fitness of the month.

Choices where the study sheet leaves room, written before the first run:
- One robust regression (Huber) holds freshness, rest days and the acute to chronic ratio together.
- Freshness and the ratio are the values at the end of the day before the run.
- Rest days are full days without a run before this one: 0, 1, 2, 3 or more. The reference is 1 day.
- Realistic changes: from the 1st to the 3rd quartile for freshness and the ratio, from 1 to 3 or more rest days.
- The first 42 days are counted from the first run.
- The smallest detectable effect is 2.8 standard errors (80 % power at the 5 % level).
- Quality is computed once, so the intervals leave out the uncertainty of the study 1 model.
- The sensitivity rule builds TRIMP, daily load and regression again with another resting heart rate.

Complement added after the first results, exploratory only: the same regression with CTL and ATL as two terms
instead of their difference. It tells which of the two carries the effect of freshness.
"""

import sys

import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import spearmanr

from running import DB_PATH, athlete
from running.features.build import daily_load, run_loads
from running.models import fitness
from running.models.common import fmt_num, interval, week_bootstrap, week_start, write_mart, write_results

SETTLE_DAYS = 42
SPLIT_TERMS = {"ctl": "Forme de fond (CTL) seule, du 1er au 3e quartile",
               "atl": "Fatigue (ATL) seule, du 1er au 3e quartile"}  # fmt: skip
MIN_EFFECT = 1.0  # percent of speed
POWER_FACTOR = 2.8
REST_SHIFT = 10
TERMS = {"tsb": "Fraîcheur (TSB), du 1er au 3e quartile", "rest": "3 jours de repos ou plus, contre 1",
         "acwr": "Rapport aigu sur chronique, du 1er au 3e quartile"}  # fmt: skip


def run_quality(seg: pd.DataFrame) -> pd.DataFrame:
    """Mean residual of the study 1 model for each run, in percent of speed."""
    months = fitness.month_range(seg["local_date"])
    coef, index = fitness.fit(seg, months)
    predicted = fitness.conditions(seg) @ coef + index[months.get_indexer(seg["month"])]
    residual = np.log(seg["speed_mps"]) - predicted
    out = seg.assign(residual=residual).groupby("run_id").agg(
        local_date=("local_date", "first"), residual=("residual", "mean"), n_segments=("residual", "size"),
        avg_hr=("avg_hr", "mean"),
    )  # fmt: skip
    out["quality_pct"] = 100 * (np.exp(out.pop("residual")) - 1)
    return out.reset_index()


def before_run(runs: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    """Freshness, ratio and rest days known before each run. The first 42 days are left out."""
    day = pd.to_datetime(runs["local_date"])
    eve = daily.reindex(day - pd.Timedelta(days=1))
    out = runs.assign(**{c: eve[c].to_numpy() for c in ("ctl", "atl", "tsb", "acwr")})
    run_days = np.sort(daily.index[daily["n_runs"] > 0])
    previous = np.searchsorted(run_days, day.to_numpy()) - 1
    gap = np.where(previous >= 0, (day.to_numpy() - run_days[previous]) / np.timedelta64(1, "D"), np.nan)
    out["rest_days"] = gap - 1
    out = out[day.to_numpy() >= daily.index.min() + pd.Timedelta(days=SETTLE_DAYS)]
    return out.dropna(subset=["tsb", "acwr", "rest_days", "quality_pct"]).reset_index(drop=True)


def regression(data: pd.DataFrame, columns: list[str]) -> np.ndarray:
    """Robust coefficients of quality on these columns, then on 0, 2 and 3 or more rest days against 1."""
    rest = data["rest_days"].clip(upper=3)
    x = np.column_stack([np.ones(len(data)), data[columns], rest == 0, rest == 2, rest == 3]).astype(float)
    if np.linalg.matrix_rank(x) < x.shape[1]:
        return np.full(x.shape[1], np.nan)
    return sm.RLM(data["quality_pct"].to_numpy(), x, M=sm.robust.norms.HuberT()).fit().params


def effects(data: pd.DataFrame, steps: dict[str, float]) -> np.ndarray:
    """Effect on quality of a realistic change of each factor, in percent of speed, in the order of TERMS."""
    b = regression(data, ["tsb", "acwr"])
    return np.array([b[1] * steps["tsb"], b[5], b[2] * steps["acwr"]])


def split_effects(data: pd.DataFrame, steps: dict[str, float]) -> np.ndarray:
    """Same regression with CTL and ATL instead of TSB. Effects in the order of SPLIT_TERMS."""
    b = regression(data, ["ctl", "atl", "acwr"])
    return np.array([b[1] * steps["ctl"], b[2] * steps["atl"]])


def quartile_steps(data: pd.DataFrame, columns: list[str]) -> dict[str, float]:
    return {c: float(data[c].quantile(0.75) - data[c].quantile(0.25)) for c in columns}


def analyse(quality: pd.DataFrame, daily: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Runs used, then one row per factor with its effect, interval, smallest detectable effect and verdict."""
    data = before_run(quality, daily)
    data["week"] = week_start(data["local_date"]).to_numpy()
    steps = quartile_steps(data, ["tsb", "acwr"])
    draws = week_bootstrap([data], lambda s: effects(s, steps))
    low, high = interval(draws)
    table = pd.DataFrame({"factor": list(TERMS), "effect": effects(data, steps), "low": low, "high": high,
                          "detectable": POWER_FACTOR * np.nanstd(draws, axis=0)})  # fmt: skip
    excludes_zero = (table["low"] > 0) | (table["high"] < 0)
    table["has_effect"] = excludes_zero & (table["effect"].abs() >= MIN_EFFECT)
    return data, table


def main() -> int:
    body = athlete.load()
    with duckdb.connect(str(DB_PATH)) as con:
        quality = run_quality(fitness.load_segments(con))
        points = con.execute(
            "SELECT run_id, elapsed_s, heart_rate_filled FROM core.track_points ORDER BY run_id, point_idx"
        ).df()
        runs = con.execute("SELECT run_id, moving_time_s, distance_km, local_date FROM core.runs").df()
        last_day = con.execute("SELECT max(day) FROM core.daily_load").fetchall()[0][0]
        felt = con.execute("SELECT run_id, rpe, feel FROM core.runs WHERE rpe IS NOT NULL").df()

        tables, samples = {}, {}
        for shift in (0, -REST_SHIFT, REST_SHIFT):
            loads = run_loads(points, runs, body.hr_rest + shift, body.hr_max)
            samples[shift], tables[shift] = analyse(quality, daily_load(loads, last_day))
        data = samples[0]
        write_mart(con, "run_quality", quality.merge(
            data[["run_id", "tsb", "acwr", "rest_days"]], on="run_id", how="left"))  # fmt: skip
        write_mart(con, "load_effects", pd.concat(
            [t.assign(hr_rest_shift=s) for s, t in tables.items()], ignore_index=True))  # fmt: skip

        rest = data["rest_days"].clip(upper=3).value_counts()
        counts = ", ".join(f"{int(d)}{'+' if d == 3 else ''} j : {rest.get(d, 0)}" for d in range(4))
        results = []
        for i, (factor, label) in enumerate(TERMS.items()):
            row = tables[0].iloc[i]
            others = [tables[s].iloc[i] for s in (-REST_SHIFT, REST_SHIFT)]
            changed = any(o["has_effect"] != row["has_effect"] for o in others)
            results.append({
                "item": f"effect_{factor}", "label": label, "unit": "% de vitesse",
                "value": row["effect"], "low": row["low"], "high": row["high"], "n": len(data),
                "criterion": "intervalle sans zéro et effet d'au moins 1 %",
                "verdict": "effet" if row["has_effect"] else "pas d'effet mesurable avec mes données",
                "note": f"plus petit effet détectable {fmt_num(row['detectable'])} %. Cardio de repos 10 bpm plus bas : "
                        f"{fmt_num(others[0]['effect'])} %, plus haut : {fmt_num(others[1]['effect'])} %, "
                        f"verdict {'modifié' if changed else 'inchangé'}"
                        + (f". Sorties par jours de repos : {counts}" if factor == "rest" else ""),
            })  # fmt: skip
        # Complement with CTL and ATL apart, exploratory.
        split = {s: split_effects(d, quartile_steps(d, list(SPLIT_TERMS))) for s, d in samples.items()}
        steps = quartile_steps(data, list(SPLIT_TERMS))
        low, high = interval(week_bootstrap([data], lambda s: split_effects(s, steps)))
        for i, (factor, label) in enumerate(SPLIT_TERMS.items()):
            results.append({
                "item": f"split_{factor}", "label": label, "unit": "% de vitesse",
                "value": split[0][i], "low": low[i], "high": high[i], "n": len(data),
                "criterion": "aucun", "verdict": "exploratoire, après coup",
                "note": f"Cardio de repos 10 bpm plus bas : {fmt_num(split[-REST_SHIFT][i])} %, "
                        f"plus haut : {fmt_num(split[REST_SHIFT][i])} %. "
                        f"Corrélation entre CTL et ATL : {fmt_num(data['ctl'].corr(data['atl']), 2)}",
            })  # fmt: skip
        # Secondary measure, described only.
        joined = felt.merge(data, on="run_id")
        for column, label in (("rpe", "Effort ressenti"), ("feel", "Sensation")):
            pair = joined[[column, "tsb", "quality_pct"]].dropna()
            rho = [spearmanr(pair[column], pair[c]).statistic if len(pair) > 3 and pair[column].nunique() > 1 else np.nan
                   for c in ("tsb", "quality_pct")]  # fmt: skip
            results.append({"item": column, "label": f"{label}, corrélation avec la fraîcheur", "unit": "rho",
                            "value": rho[0], "n": len(pair), "criterion": "aucun", "verdict": "descriptif",
                            "note": f"corrélation avec la qualité {fmt_num(rho[1], 2)}"})  # fmt: skip
        print(f"  correlation between freshness and ratio: {data['tsb'].corr(data['acwr']):.2f}")
        write_results(con, "4", results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
