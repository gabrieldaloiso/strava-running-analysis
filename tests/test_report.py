"""Report: no heart rate limit gets out. All data are synthetic."""

import pytest

from running.athlete import Athlete
from running.report.__main__ import check_private


@pytest.mark.parametrize("text", ["repos à 33 bpm", "max 244 bpm", '"hr_max": 1'])
def test_heart_rate_limits_stop_the_report(text):
    body = Athlete(hr_rest=33, hr_max=244, easy_below=150, hard_above=170)
    check_private("À 150 bpm, plus 10 bpm, 133 bpm", body)
    with pytest.raises(SystemExit):
        check_private(text, body)
