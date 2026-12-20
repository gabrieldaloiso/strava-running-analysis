"""Three time scenarios per distance, from the records to date and the Riegel formula.

- Sources: best reliable time to date on 1, 5, 10, 15, 21.0975 and 30 km.
- A source is used when target / 2 <= source distance <= target x 2.
- Each source predicts T x (target / d) ^ 1.06.
- Optimistic is the fastest prediction, cautious the slowest, realistic the median.
- No scenario with fewer than 2 sources.

marts.forecast_scenarios_monthly holds the scenarios at each month end, with the efforts dated up to it.
The current month uses all the data, so its rows are the current scenarios.
"""

import sys
from datetime import date
from statistics import median

import duckdb
import pandas as pd

from running import DB_PATH
from running.models.common import MARATHON_M, SEMI_M, fmt_time, load_efforts, write_mart

RIEGEL_EXP = 1.06
MIN_SOURCES = 2
TARGETS = (5000, 10000, SEMI_M, 30000, MARATHON_M)
SCENARIOS = {"Prudent": max, "Réaliste": median, "Optimiste": min}


def scenarios(records: dict[float, float], target_m: float) -> dict[str, int | None]:
    """Seconds on target_m for each scenario, from the records as {meters: seconds}."""
    times = [t * (target_m / d) ** RIEGEL_EXP for d, t in records.items() if target_m / 2 <= d <= target_m * 2]
    return {name: round(pick(times)) if len(times) >= MIN_SOURCES else None for name, pick in SCENARIOS.items()}


def history(efforts: pd.DataFrame, today: date) -> pd.DataFrame:
    """Scenarios at each month end, from the first month with an effort to the current month."""
    rows = []
    for month in pd.period_range(efforts["date"].min(), today, freq="M"):
        known = efforts[efforts["date"] <= month.end_time.date()]
        records = known.groupby("target_m")["time_s"].min().to_dict()
        for target in TARGETS:
            for order, (name, time_s) in enumerate(scenarios(records, target).items(), 1):
                rows.append((month.start_time.date(), float(target), name, order, time_s))
    return pd.DataFrame(rows, columns=["month", "target_m", "scenario", "scenario_order", "time_s"])


def main() -> int:
    with duckdb.connect(str(DB_PATH)) as con:
        table = history(load_efforts(con), date.today())
        write_mart(con, "forecast_scenarios_monthly", table)
    for target, rows in table[table["month"] == table["month"].max()].groupby("target_m"):
        print(f"{target / 1000:g} km:", ", ".join(
            f"{r.scenario} {'-' if pd.isna(r.time_s) else fmt_time(r.time_s)}" for r in rows.itertuples()))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
