"""Run every model in order, then export the study marts: python -m running.models"""

import sys

import duckdb

from running import DB_PATH, publish
from running.models import corrected, endurance, fitness, forecast, load, marathon, scenarios, stride

STEPS = [marathon, scenarios, fitness, forecast, corrected, endurance, load, stride]

if __name__ == "__main__":
    for step in STEPS:
        print(f"\n{step.__name__}")
        if code := step.main():
            sys.exit(code)
    with duckdb.connect(str(DB_PATH)) as con:
        publish.export(con)
