"""Each study must find an effect planted in synthetic data."""

import numpy as np
import pandas as pd
import pytest

from running.models import fitness, forecast


def segments(gain_per_month=0.02, switch=0.0, seed=0):
    """Six months of segments with known effects of heart rate, grade, heat and duration."""
    rng = np.random.default_rng(seed)
    n = 600
    day = pd.Timestamp("2025-01-01") + pd.to_timedelta(np.sort(rng.integers(0, 181, n)), unit="D")
    seg = pd.DataFrame({
        "run_id": np.arange(n) // 5, "local_date": day, "avg_hr": rng.normal(150, 10, n),
        "grade": rng.normal(0, 0.01, n), "temperature_c": rng.uniform(0, 25, n), "minutes": rng.uniform(10, 80, n),
        "device": np.where(day < "2025-04-01", "phone", "fr165"),
    })  # fmt: skip
    log_speed = (
        np.log(3) + 0.005 * (seg["avg_hr"] - 150) - 3 * seg["grade"] - 0.001 * (seg["temperature_c"] - 15)
        - 0.0005 * (seg["minutes"] - 20) + gain_per_month * (day.month - 1) + switch * (seg["device"] != "phone")
    )  # fmt: skip
    seg["speed_mps"] = np.exp(log_speed)
    return seg.assign(month=fitness.month_start(seg["local_date"]), week=fitness.week_start(seg["local_date"]))


def test_fitness_model_recovers_the_planted_effects():
    seg = segments()
    coef, index = fitness.fit(seg, fitness.month_range(seg["local_date"]))
    assert coef == pytest.approx([0.005, -3, -0.001, -0.0005])
    assert index == pytest.approx(np.log(3) + 0.02 * np.arange(6))


def test_month_without_data_has_no_index():
    seg = segments()
    months = fitness.month_range(seg["local_date"])
    index = fitness.fit(seg[seg["month"] != months[2]], months)[1]
    assert np.isnan(index).tolist() == [False, False, True, False, False, False]


def test_device_switch_is_measured():
    seg = segments(gain_per_month=0, switch=0.05)
    coef, _ = fitness.fit(seg, fitness.month_range(seg["local_date"]))
    assert fitness.switch_gap(seg, coef)[0] == pytest.approx(0.05)


def forecast_data(last_time=None):
    """Nine months of steady progress, with one hard 5 km per month."""
    from running.models.progression import Progression

    rng = np.random.default_rng(3)
    day = pd.Timestamp("2025-01-01") + pd.to_timedelta(np.sort(rng.integers(0, 273, 900)), unit="D")
    seg = pd.DataFrame({
        "run_id": np.arange(900) // 5, "local_date": day, "avg_hr": rng.normal(150, 10, 900), "grade": 0.0,
        "temperature_c": rng.uniform(0, 25, 900), "minutes": rng.uniform(10, 80, 900), "device": "fr165",
    })  # fmt: skip
    seg["speed_mps"] = np.exp(np.log(3) + 0.005 * (seg["avg_hr"] - 150) + 0.02 * (day.month - 1))
    seg = seg.assign(month=fitness.month_start(seg["local_date"]), week=fitness.week_start(seg["local_date"]))
    dates = pd.date_range("2025-01-15", periods=9, freq="MS") + pd.Timedelta(days=14)
    times = 1500 * np.exp(-0.02 * np.arange(9))
    times[-1] = last_time or times[-1]
    efforts = pd.DataFrame({"run_id": range(9), "target_m": 5000.0, "time_s": times, "is_hard": True, "date": dates})
    return seg, fitness.hard_vdot(efforts), Progression(efforts, pd.Timestamp("2025-01-01"), dates[-1])


def test_forecast_beats_both_rules_on_steady_progress():
    tests = forecast.backtest(*forecast_data())
    assert tests["err_s"].mean() < 0.5 * min(tests["err_r1_s"].mean(), tests["err_r2_s"].mean())


def test_forecast_never_sees_the_future():
    a, b = (forecast.backtest(*forecast_data(t)) for t in (None, 900.0))
    assert a["predicted_s"].tolist() == b["predicted_s"].tolist()


def test_forecast_verdicts():
    assert forecast.verdict(7, 1, 10, 10) == "données insuffisantes"
    assert forecast.verdict(8, 9, 10, 10) == "validé"
    assert forecast.verdict(8, 9, 10, 8) == "non validé"
