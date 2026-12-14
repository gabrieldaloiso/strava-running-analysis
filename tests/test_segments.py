"""Segments of 1 km on a synthetic run."""

import numpy as np
import pytest

from running.features.segments import split_km


def run(speed=2.5, seconds=1000, grade=0.0):
    t = np.arange(seconds + 1, dtype=float)
    d = speed * t
    return t, d, 50 + grade * d, np.full(len(t), 150.0)


def test_full_kilometers_only():
    seg = split_km(*run())
    assert seg["km_index"].tolist() == [0, 1]
    assert seg["duration_s"].tolist() == [400, 400]
    assert seg["speed_mps"].tolist() == [2.5, 2.5]


def test_grade_and_missing_altitude():
    t, d, alt, hr = run(grade=0.02)
    assert split_km(t, d, alt, hr)["grade"].to_numpy() == pytest.approx([0.02, 0.02])
    alt[0] = np.nan
    assert split_km(t, d, alt, hr)["grade"].isna().tolist() == [True, False]


def test_usability_is_judged_per_segment():
    t, d, alt, hr = run()
    hr[100:200] = np.nan  # 25 % of the first segment
    seg = split_km(t, d, alt, hr)
    assert seg["hr_usable"].tolist() == [False, True]
    assert seg["avg_hr"].tolist() == [150, 150]


def test_slow_segment_is_a_stop():
    assert split_km(*run(speed=1.25))["has_stop"].all()
    assert not split_km(*run())["has_stop"].any()
