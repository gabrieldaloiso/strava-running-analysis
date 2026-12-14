"""Personal physiology, read from config/athlete.csv. The file is local and its values are never printed."""

from pathlib import Path
from typing import NamedTuple

import pandas as pd

from running import ROOT

PATH = ROOT / "config" / "athlete.csv"


class Athlete(NamedTuple):
    hr_rest: float
    hr_max: float
    easy_below: float  # share of hr_max
    hard_above: float  # share of hr_max


def load(path: Path = PATH) -> Athlete:
    if not path.exists():
        raise SystemExit(
            "config/athlete.csv is missing. Copy config/athlete.example.csv to config/athlete.csv "
            "and write your own resting and max heart rate in it."
        )
    values = pd.read_csv(path).set_index("parameter")["value"]
    missing = [f for f in Athlete._fields if f not in values]
    if missing:
        raise SystemExit(f"config/athlete.csv has no value for: {', '.join(missing)}")
    athlete = Athlete(**{f: float(values[f]) for f in Athlete._fields})
    if not (20 < athlete.hr_rest < athlete.hr_max < 250 and 0 < athlete.easy_below < athlete.hard_above < 1):
        raise SystemExit("config/athlete.csv holds impossible values. Check resting and max heart rate, then the shares.")
    return athlete
