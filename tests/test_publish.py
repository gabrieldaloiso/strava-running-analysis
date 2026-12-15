"""Public subset: day dates become months. All data are synthetic."""

import pytest

from running.publish import DAY, month_only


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
