"""Public subset: day dates become months. All data are synthetic."""

import pytest

from running.athlete import Athlete
from running.publish import DAY, month_only, public_problems


@pytest.mark.parametrize("text, expected", [
    ("5 km du 07/12/2026 (0:19:27)", "5 km de décembre 2026 (0:19:27)"),
    ("semi du 22/08/2026", "semi d'août 2026"),
    ("12 semaines au 13/12/2026", "12 semaines jusqu'à décembre 2026"),
    ("le 03/10/2026", "en octobre 2026"),
    ("VDOT du 15 km du 09/12, volume", "VDOT du 15 km de décembre, volume"),
    ("après l'enregistrement (14/12/2026)", "après l'enregistrement (décembre 2026)"),
    ("11/2025 à 01/2026", "11/2025 à 01/2026"),
])  # fmt: skip
def test_days_become_months(text, expected):
    assert month_only(text) == expected
    assert not DAY.search(month_only(text))


@pytest.mark.parametrize("text", [
    "week_start,km\n2026-12-01,40\n", "month,session_type\n2026-12-01,x\n", "month,max_hr\n2026-12-01,1\n",
    "month,note\n2026-12-01,VDOT 50\n", "month,note\n2026-12-01,sous 171 bpm\n", "month,km\n2026-12-07,12\n",
])  # fmt: skip
def test_dashboard_tabs_refuse_private_content(text):
    body = Athlete(hr_rest=33, hr_max=244, easy_below=0.7, hard_above=0.85)
    assert public_problems("volume_monthly.csv", text, body)
    assert not public_problems("volume_monthly.csv", "month,hr_ref_pace\n2026-12-01,150.2\n", body)


def test_vo2max_is_allowed_in_public():
    body = Athlete(hr_rest=33, hr_max=244, easy_below=0.7, hard_above=0.85)
    assert not public_problems("overview_kpis.csv", "n_runs,vo2max_latest,vo2max_month_label\n9,51,déc. 2026\n", body)
