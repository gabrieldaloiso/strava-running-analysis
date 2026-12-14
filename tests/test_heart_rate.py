"""Heart rate interpolation, coverage, TRIMP and its scaling. All data are synthetic."""

import numpy as np
import pytest

from running.features import heart_rate as h

NAN = np.nan


def test_interpolation_is_linear_up_to_30_s():
    t = np.array([0, 10, 20, 30])
    assert h.interpolate(t, np.array([100, NAN, NAN, 130])).tolist() == [100, 110, 120, 130]


def test_longer_gaps_and_both_ends_stay_empty():
    t = np.array([0, 5, 20, 36, 40, 45])
    out = h.interpolate(t, np.array([NAN, 100, NAN, 120, 124, NAN]))
    assert np.isnan(out[[0, 2, 5]]).all()
    assert out[[1, 3, 4]].tolist() == [100, 120, 124]


def test_interpolation_without_enough_samples():
    assert np.isnan(h.interpolate(np.arange(3), np.array([NAN, NAN, NAN]))).all()


def test_coverage_is_weighted_by_time_and_ignores_pauses():
    # 20 s with heart rate, 20 s without, then a pause of 500 s, then 40 s with heart rate.
    t = np.array([0, 20, 30, 40, 540, 560, 580])
    hr = np.array([150, 150, NAN, 150, 150, 150, 150])
    assert h.coverage(t, hr) == pytest.approx(60 / 80)


def test_mean_hr_is_weighted_by_time():
    assert h.mean_hr(np.array([0, 10, 40]), np.array([100, 100, 160])) == pytest.approx((10 * 100 + 30 * 130) / 40)


def test_trimp_of_a_constant_hour():
    t = np.arange(0, 3601)
    hr = np.full(len(t), 150.0)  # r = 0.75 with 60 and 180
    assert h.trimp(t, hr, 60, 180) == pytest.approx(60 * 0.75 * 0.64 * np.exp(1.92 * 0.75))


def test_scaled_trimp_matches_the_full_run():
    t = np.arange(0, 3601)
    hr = np.full(len(t), 150.0)
    full = h.trimp(t, hr, 60, 180)
    hr[2400:] = NAN
    covered = h.coverage(t, hr)
    assert covered == pytest.approx(2399 / 3600)
    assert h.scale_trimp(h.trimp(t, hr, 60, 180), covered) == pytest.approx(full)


def test_trimp_is_not_scaled_under_half_coverage():
    assert np.isnan(h.scale_trimp(40.0, 0.49))
    assert h.scale_trimp(40.0, 0.5) == 80
