"""Decoupling, fatigue exponent, rolling validation and bootstrap by week. All data are synthetic."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from running.models import common
from running.models.endurance import decoupling, drift_slope, fatigue_exponent, zone_seconds
from running.models.marathon import scenarios
from running.models.progression import Progression


def long_run(hr_second=150.0):
    """10 min of warm up, then 60 min at 3 m/s with a chosen heart rate in the second half."""
    t = np.arange(0, 4201, dtype=float)
    return t, 3 * t, np.where(t < 2400, 150.0, hr_second)


def test_decoupling():
    assert decoupling(*long_run()) == pytest.approx(0)
    assert decoupling(*long_run(160.0)) == pytest.approx(100 * (1 - 150 / 160), abs=0.01)


def test_decoupling_ignores_a_pause():
    t, d, hr = long_run(160.0)
    t[3000:] += 600
    assert decoupling(t, d, hr) == pytest.approx(100 * (1 - 150 / 160), abs=0.05)


def test_decoupling_needs_both_halves():
    t, d, hr = long_run()
    hr[2500:3000] = np.nan  # 28 % of the second half
    assert np.isnan(decoupling(t, d, hr))


def test_fatigue_exponent_uses_hard_efforts_only():
    target = np.array([1000.0, 5000.0, 10000.0, 5000.0])
    df = pd.DataFrame({"target_m": target, "time_s": 0.2 * target**1.08, "is_hard": [True, True, True, False]})
    df.loc[3, "time_s"] *= 2
    assert fatigue_exponent(df) == pytest.approx(1.08)


def test_rolling_origins():
    months = pd.date_range("2025-01-01", periods=8, freq="MS")
    got = [(o.month, {h: m.month for h, m in f.items()}) for o, f in common.rolling_origins(months)]
    assert got == [(6, {1: 7, 2: 8}), (7, {1: 8})]


def efforts(last_time=1200.0):
    months = pd.date_range("2025-01-01", periods=9, freq="MS")
    times = np.append(np.linspace(1500, 1300, 8), last_time)
    return pd.DataFrame({"run_id": range(9), "target_m": 5000.0, "time_s": times, "is_hard": True, "date": months.date})


def test_backtest_never_sees_the_future():
    """Changing the last month moves the errors, never a prediction made before it."""
    start, latest = pd.Timestamp("2025-01-01"), date(2025, 9, 1)
    a = Progression(efforts(), start, latest).backtest()
    b = Progression(efforts(900.0), start, latest).backtest()
    assert len(a) == 6
    assert a["predicted_s"].tolist() == b["predicted_s"].tolist()
    assert a["err_s"].tolist() != b["err_s"].tolist()


def test_bootstrap_keeps_weeks_together():
    df = pd.DataFrame({"week": np.repeat(pd.date_range("2025-01-06", periods=10, freq="7D"), 3), "x": range(30)})

    def whole_weeks(sample):
        assert (sample.groupby("week").size() % 3 == 0).all()
        return sample["x"].size

    assert (common.week_bootstrap([df], whole_weeks, n=50) == 30).all()


def test_bootstrap_interval():
    """Runs of one week are copies, so the interval must match 100 weeks and not 500 runs."""
    rng = np.random.default_rng(1)
    weeks = pd.date_range("2024-01-01", periods=100, freq="7D")
    df = pd.DataFrame({"week": np.repeat(weeks, 5), "x": np.repeat(rng.normal(0, 1, 100), 5)})
    low, high = common.interval(common.week_bootstrap([df], lambda s: s["x"].mean()))
    assert low[0] < df["x"].mean() < high[0]
    assert (high - low)[0] == pytest.approx(2 * 1.96 / np.sqrt(100), rel=0.2)


def test_bootstrap_is_reproducible():
    df = pd.DataFrame({"week": range(8), "x": range(8)})
    a, b = (common.week_bootstrap([df], lambda s: s["x"].mean(), n=20) for _ in range(2))
    assert (a == b).all()


def test_marathon_scenarios_are_ordered():
    days = pd.date_range("2025-01-06", periods=20, freq="7D").date
    runs = pd.DataFrame({"run_id": range(20), "date": days, "distance_km": 25.0})
    target = np.array([5000, 10000, 15000, common.SEMI_M])
    eff = pd.DataFrame({"run_id": 18, "target_m": target, "time_s": 0.2 * target**1.06, "date": days[18]})
    table, longest = scenarios(runs, eff)
    assert table["marathon_s"].is_monotonic_increasing
    assert longest["target_m"] == common.SEMI_M


def test_zone_seconds():
    t = np.arange(0, 41, 10.0)
    hr = np.array([100, 100, 100, 170, np.nan])  # intervals at 100, 100, 135, then unknown
    assert zone_seconds(t, hr, [120, 150]).tolist() == [20, 10, 0]
    assert zone_seconds(t, hr, [100, 135]).tolist() == [0, 20, 10]


def test_drift_slope_per_month():
    days = pd.date_range("2025-10-01", periods=6, freq="30D")
    df = pd.DataFrame({"local_date": days, "drift_pct": 8 - 0.5 * np.arange(6) * 30 / 30.4375})
    assert drift_slope(df) == pytest.approx(-0.5)
