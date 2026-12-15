"""Marathon scenarios, with inputs chosen by rules and never typed by hand.

- Optimistic: the faster VDOT equivalence between the recent 15 km and the recent half marathon.
  Shorter distances are left out, because speed is ahead of endurance in these data.
- Realistic: median of the 4 Vickers and Vertosick variants, with the mean weekly volume.
- Cautious: the slowest of the 4 variants.
- riegel_perso_s is a check, not a scenario: Riegel with the personal exponent of study 3,
  from the longest reliable effort of the window.

Recent means the last RECENT_WEEKS complete ISO weeks (Europe/Paris). The week of the latest run is
not complete, so it is left out. Without a recent effort, the best reliable one is used and the text says so.
No marathon exists in the data, so no scenario can be validated.
marathon_scenarios_monthly repeats the same computation at each month end, with only the runs and efforts
dated up to it, from the first month with a 5 km, 10 km, 15 km and semi effort to the current month.
The current month holds all the data, so its rows equal marathon_scenarios.
The Vickers and Vertosick coefficients come from a secondary source (Dracopoulos et al., 2017).
"""

import sys
from datetime import date, timedelta

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import brentq

from running import DB_PATH, EXPORTS
from running.models.common import (
    MARATHON_M,
    SEMI_M,
    dist_label,
    fmt_date,
    fmt_num,
    fmt_time,
    load_efforts,
    load_runs,
    vdot,
    write_mart,
)
from running.models.endurance import fatigue_exponent

RECENT_WEEKS = 12
RIEGEL_EXP = 1.06
KM_PER_MILE = 1.609344


def marathon_from_vdot(target_vdot: float) -> float:
    """Marathon time in seconds that gives the same VDOT."""
    return brentq(lambda t: vdot(MARATHON_M, t) - target_vdot, 2 * 3600, 8 * 3600)


def riegel(distance_m: float, time_s: float, exponent: float) -> float:
    """Marathon time from one effort."""
    return time_s * (MARATHON_M / distance_m) ** exponent


def vv_model_1(race_m: float, race_s: float, miles: float) -> float:
    """Vickers and Vertosick model 1: one race and weekly mileage."""
    velocity = 0.16018617 + 0.83076202 * MARATHON_M / riegel(race_m, race_s, 1.07) + 0.06423826 * (miles / 10)
    return MARATHON_M / velocity


def vv_model_2(short_m: float, short_s: float, long_m: float, long_s: float, miles: float) -> float:
    """Vickers and Vertosick model 2: two races and weekly mileage."""
    k_races = np.log(long_s / short_s) / np.log(long_m / short_m)
    k_marathon = 1.4510756 - 0.23797948 * k_races - 0.01410023 * (miles / 10)
    return long_s * (MARATHON_M / long_m) ** k_marathon


def describe(effort: dict) -> str:
    """Readable text of one selected effort."""
    text = f"{dist_label(effort['target_m'])} du {fmt_date(effort['date'])} ({fmt_time(effort['time_s'])})"
    if effort["fallback"]:
        text += f", meilleur effort historique, aucun sur les {RECENT_WEEKS} dernières semaines"
    return text


def short(effort: dict) -> str:
    """Short text of one selected effort, date as dd/mm."""
    return f"{dist_label(effort['target_m'])} du {effort['date']:%d/%m}"


def scenarios(runs: pd.DataFrame, efforts: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """The three scenarios with their texts, then the longest recent effort used by the Riegel checks."""
    latest = runs["date"].max()
    window_end = latest - timedelta(days=latest.weekday())  # Monday, excluded
    last_full_week = window_end - timedelta(days=1)  # Sunday
    window_start = window_end - timedelta(weeks=RECENT_WEEKS)  # Monday, included
    recent = efforts[(efforts["date"] >= window_start) & (efforts["date"] < window_end)]

    def pick(target_m: float) -> dict:
        pool = recent[recent["target_m"] == target_m]
        fallback = pool.empty
        if fallback:
            pool = efforts[efforts["target_m"] == target_m]
        row = pool.loc[pool["time_s"].idxmin()]
        return {"target_m": target_m, "time_s": row["time_s"], "date": row["date"], "fallback": fallback}

    inputs = {t: pick(t) for t in (5000, 10000, 15000, SEMI_M)}

    # Kilometers per ISO week on Paris dates. A week with no run counts as 0.
    first_run = runs["date"].min()
    first_monday = first_run + timedelta(days=(7 - first_run.weekday()) % 7)
    weeks = pd.period_range(pd.Timestamp(first_monday), pd.Timestamp(last_full_week), freq="W-SUN")
    weekly_km = (
        runs.groupby(pd.to_datetime(runs["date"]).dt.to_period("W-SUN"))["distance_km"].sum()
        .reindex(weeks, fill_value=0)
    )  # fmt: skip
    km = weekly_km.tail(RECENT_WEEKS).mean()
    miles = km / KM_PER_MILE

    e5, e10, e15, esemi = inputs.values()
    variants = [
        ("V&V modèle 1 (semi)", [esemi], vv_model_1(SEMI_M, esemi["time_s"], miles)),
        ("V&V modèle 1 (15 km)", [e15], vv_model_1(15000, e15["time_s"], miles)),
        ("V&V modèle 2 (5 km + 15 km)", [e5, e15], vv_model_2(5000, e5["time_s"], 15000, e15["time_s"], miles)),
        ("V&V modèle 2 (10 km + semi)", [e10, esemi],
         vv_model_2(10000, e10["time_s"], SEMI_M, esemi["time_s"], miles)),
    ]  # fmt: skip
    slow_name, slow_inputs, slow_s = max(variants, key=lambda v: v[2])

    by_vdot = {t: marathon_from_vdot(vdot(t, inputs[t]["time_s"])) for t in (15000, SEMI_M)}
    best = inputs[min(by_vdot, key=by_vdot.get)]

    # Short labels for the dashboard, at most 50 characters.
    slow_short = f"Variante V&V la plus lente, {' et '.join(short(e) for e in slow_inputs)}"
    if len(slow_short) > 50:
        slow_short = f"Variante V&V la plus lente, {' et '.join(dist_label(e['target_m']) for e in slow_inputs)}"

    table = pd.DataFrame(
        [
            ("optimiste", round(min(by_vdot.values())),
             f"VDOT du {describe(best)}, si une préparation fait monter le volume"),
            ("réaliste", round(np.median([v[2] for v in variants])),
             f"Médiane des 4 variantes V&V avec les efforts récents ({' ; '.join(describe(e) for e in inputs.values())}) "
             f"et {fmt_num(km)} km par semaine sur les {RECENT_WEEKS} semaines au {fmt_date(last_full_week)}"),
            ("prudent", round(slow_s),
             f"Variante V&V la plus lente, {slow_name}, avec le {' et le '.join(describe(e) for e in slow_inputs)}"),
        ],
        columns=["scénario", "marathon_s", "hypothèse"],
    )  # fmt: skip
    table["marathon"] = table["marathon_s"].apply(fmt_time)
    table["allure_par_km"] = (table["marathon_s"] / (MARATHON_M / 1000)).apply(fmt_time).str[2:]
    table["hypothese_courte"] = [
        f"VDOT du {short(best)}, volume en hausse",
        "Médiane des 4 variantes V&V, volume actuel",
        slow_short,
    ]

    pool = recent if not recent.empty else efforts
    longest = pool[pool["target_m"] == pool["target_m"].max()]
    longest = longest.loc[longest["time_s"].idxmin()]
    return table, {**longest[["target_m", "time_s", "date"]], "fallback": recent.empty}


ORDER = {"optimiste": 1, "réaliste": 2, "prudent": 3}
INPUTS = {5000, 10000, 15000, SEMI_M}


def with_check(runs: pd.DataFrame, efforts: pd.DataFrame) -> tuple[pd.DataFrame, dict, float]:
    """Scenarios with the personal Riegel check and the scenario order, then the longest effort and k."""
    table, longest = scenarios(runs, efforts)
    k = fatigue_exponent(efforts)
    table["riegel_perso_s"] = round(riegel(longest["target_m"], longest["time_s"], k))
    table["scenario_order"] = table["scénario"].map(ORDER)
    return table, longest, k


def history(runs: pd.DataFrame, efforts: pd.DataFrame, today: date) -> pd.DataFrame:
    """Scenarios at each month end, from the data dated up to it. The current month uses all the data."""
    out = []
    for month in pd.period_range(runs["date"].min(), today, freq="M"):
        end = month.end_time.date()
        known = efforts[efforts["date"] <= end]
        if INPUTS <= set(known["target_m"]):
            table = with_check(runs[runs["date"] <= end], known)[0]
            out.append(table.assign(month=month.start_time.date()))
    table = pd.concat(out, ignore_index=True).rename(columns={"scénario": "scenario"})
    return table[["month", "scenario", "scenario_order", "marathon_s", "riegel_perso_s"]]


def main() -> int:
    with duckdb.connect(str(DB_PATH)) as con:
        runs, efforts = load_runs(con), load_efforts(con)
        table, longest, k = with_check(runs, efforts)
        write_mart(con, "marathon_scenarios", table)
        write_mart(con, "marathon_scenarios_monthly", history(runs, efforts, date.today()))
    table.to_csv(EXPORTS / "marathon_scenarios.csv", index=False)
    print("Marathon:", ", ".join(f"{s} {t}" for s, t in zip(table["scénario"], table["marathon"])))
    print(f"Riegel checks from the {describe(longest)}: "
          f"{fmt_time(riegel(longest['target_m'], longest['time_s'], RIEGEL_EXP))} with {RIEGEL_EXP}, "
          f"{fmt_time(table['riegel_perso_s'].iloc[0])} with the personal exponent {k:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
