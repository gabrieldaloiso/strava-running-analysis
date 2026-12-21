"""README rendering on fake results. All data are synthetic."""

import re

import pytest

from running.report import readme

FAKE = {
    "first_month": "2025-09-01", "last_month": "2026-12-01", "n_checks": 85, "n_tests": 60,
    "overview": {"total_km": 1283.6, "n_runs": 144, "pace150_first_label": "7:29", "pace150_last_label": "6:29"},
    "fitness_ends": {"first": {"from": "2025-11", "to": "2026-01"}, "last": {"from": "2026-09", "to": "2026-11"}},
    "records": [{"distance_label": "Semi", "time_s": 6691, "month": "2026-05-01", "pace_s": 317}],
    "first_records": [{"distance_label": "Semi", "time_s": 7250, "month": "2026-01-01"}],
    "past_errors_2": [{"distance_m": 5000.0, "method_s": 176.1, "r1_s": 37.8}],
    "scenarios": [{"target": "Marathon", "prudent_label": "3:58:50", "realiste_label": "3:55:40",
                   "optimiste_label": "3:52:30", "record_label": None}],
}  # fmt: skip


def test_template_is_filled():
    template = readme.TEMPLATE.read_text(encoding="utf-8")
    assert set(re.findall(r"\{\{(\w+)\}\}", template)) == readme.values(FAKE).keys()
    text = readme.render(template, FAKE)
    assert not re.search(r"\b(None|nan)\b", text)
    for phrase in ("analyse de 16 mois", "144 sorties (1 284 km, de septembre 2025 à décembre 2026)", "en ligne](https://public.tableau.com/app/",
                   "| Semi | 2:00:50 (janvier 2026) | 1:51:31 (mai 2026) | 5:17 /km |", "| Marathon | 3:58:50 | 3:55:40 | 3:52:30 | – |",
                   "de 2 min 56 s sur 5 km, contre 38 s", "entre 3:52:30 et 3:58:50", "de 7:29 à 6:29 /km entre novembre 2025 et novembre 2026"):  # fmt: skip
        assert phrase in text, phrase


def test_unknown_key_stops_the_report():
    with pytest.raises(SystemExit):
        readme.render("{{n_runs}} {{unknown}}", FAKE)
