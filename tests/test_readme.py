"""README rendering on fake results. All data are synthetic."""

import re

import pytest

from running.report import readme

FAKE = {
    "first_month": "2025-09-01", "last_month": "2026-12-01", "n_checks": 85, "n_tests": 60,
    "overview": {"total_km": 1283.6, "n_runs": 144, "pace150_first_label": "7:29", "pace150_last_label": "6:29"},
    "fitness_ends": {"first": {"from": "2025-11", "to": "2026-01"}, "last": {"from": "2026-09", "to": "2026-11"}},
    "records": [{"distance_label": "Semi", "time_s": 6691, "month": "2026-05-01", "pace_s": 317}],
    "scenarios": [{"target": "Marathon", "prudent_label": "3:58:50", "realiste_label": "3:55:40",
                   "optimiste_label": "3:52:30", "record_label": None}],
}  # fmt: skip


def test_template_is_filled():
    template = readme.TEMPLATE.read_text(encoding="utf-8")
    assert set(re.findall(r"\{\{(\w+)\}\}", template)) == readme.values(FAKE).keys()
    text = readme.render(template, FAKE)
    assert "None" not in text and "nan" not in text
    for phrase in ("sur 16 mois", "1 284 km sur 144 sorties, de septembre 2025 à décembre 2026", "[Live dashboard](https://public.tableau.com/app/",
                   "| Semi | 1:51:31 | mai 2026 | 5:17 |", "| Marathon | 3:58:50 | 3:55:40 | 3:52:30 | – |",
                   "de 7:29 à 6:29 /km entre novembre 2025 et novembre 2026"):  # fmt: skip
        assert phrase in text, phrase


def test_unknown_key_stops_the_report():
    with pytest.raises(SystemExit):
        readme.render("{{n_runs}} {{unknown}}", FAKE)
