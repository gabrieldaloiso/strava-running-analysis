"""Report: the study sheets keep their criteria, and no heart rate limit gets out. All data are synthetic."""

import pytest

from running.athlete import Athlete
from running.report import fiches
from running.report.__main__ import check_private


def test_only_the_result_section_changes():
    head = "# Étude\n\n## Critères\n\nMAE sous R1.\n\n## Résultat\n\n"
    once = fiches.fill(f"{head}{fiches.MARKER}\n", ["Oui.", "Détail"], "2026-12-14")
    assert once.startswith(head + fiches.MARKER + "\n\n**Oui.**")
    assert fiches.fill(once, ["Oui.", "Détail"], "2026-12-14") == once
    with pytest.raises(SystemExit):
        fiches.fill(head, ["Oui."], "2026-12-14")


@pytest.mark.parametrize("text", ["repos à 33 bpm", "max 244 bpm", '"hr_max": 1'])
def test_heart_rate_limits_stop_the_report(text):
    body = Athlete(hr_rest=33, hr_max=244, easy_below=150, hard_above=170)
    check_private("À 150 bpm, plus 10 bpm, 133 bpm", body)
    with pytest.raises(SystemExit):
        check_private(text, body)
