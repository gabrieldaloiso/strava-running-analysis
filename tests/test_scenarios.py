"""Riegel scenarios: the expected table from six records, and the months."""

from datetime import date

import pandas as pd

from running.models.common import SEMI_M
from running.models.scenarios import TARGETS, history, scenarios


def seconds(clock: str) -> int:
    total = 0
    for part in clock.split(":"):
        total = total * 60 + int(part)
    return total


RECORDS = {1000: "3:29", 5000: "19:27", 10000: "39:24", 15000: "1:04:42", SEMI_M: "1:51:31", 30000: "2:46:22"}
EXPECTED = [
    ("19:27", "19:10", "18:54"),
    ("42:06", "40:33", "39:24"),
    ("1:54:33", "1:51:31", "1:32:53"),
    ("2:46:22", "2:41:58", "2:14:54"),
    ("3:58:50", "3:55:40", "3:52:30"),
]


def test_expected_table():
    records = {d: seconds(t) for d, t in RECORDS.items()}
    found = [tuple(scenarios(records, target).values()) for target in TARGETS]
    assert found == [tuple(seconds(t) for t in row) for row in EXPECTED]


def test_fewer_than_two_sources_gives_nothing():
    assert set(scenarios({1000: 200, 5000: 1200}, 5000).values()) == {None}


def test_each_month_uses_only_the_past():
    efforts = pd.DataFrame({"target_m": [5000.0, 10000.0, 5000.0], "time_s": [1500, 3100, 1200],
                            "date": [date(2026, 1, 5), date(2026, 1, 20), date(2026, 3, 1)]})  # fmt: skip
    table = history(efforts, date(2026, 3, 15))
    five = table[table["target_m"] == 5000].pivot(index="month", columns="scenario", values="time_s")
    assert len(five) == 3
    assert five["Prudent"].tolist() == [1500, 1500, 1487]
    assert five["Optimiste"].tolist() == [1487, 1487, 1200]
