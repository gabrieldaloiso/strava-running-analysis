"""Each study must find an effect planted in synthetic data."""

import numpy as np
import pandas as pd
import pytest

from running.features.heart_rate import fitness_fatigue
from running.models import fitness, forecast, load, stride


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
    return seg, fitness.hard_vdot(efforts), Progression(efforts, dates[-1])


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


def load_data(rest_effect=3.0, n_days=400):
    """Runs on random days, with a quality that depends on rest only."""
    rng = np.random.default_rng(5)
    days = pd.date_range("2025-01-06", periods=n_days, freq="D")
    ran = rng.random(n_days) < 0.45
    daily = pd.DataFrame({"load": np.where(ran, rng.uniform(40, 120, n_days), 0.0), "n_runs": ran.astype(int)}, index=days)
    daily = daily.join(fitness_fatigue(daily["load"]))
    runs = pd.DataFrame({"run_id": range(ran.sum()), "local_date": days[ran], "quality_pct": 0.0})
    data = load.before_run(runs, daily)
    rested = data.set_index("run_id")["rest_days"].reindex(runs["run_id"]).to_numpy() >= 3
    runs["quality_pct"] = rng.normal(0, 1, len(runs)) + rest_effect * rested
    return runs, daily


def test_load_study_finds_a_planted_rest_effect():
    table = load.analyse(*load_data())[1].set_index("factor")
    assert table.loc["rest", "effect"] == pytest.approx(3, abs=0.8)
    assert table["has_effect"].tolist() == [False, True, False]


def test_load_study_stays_silent_without_effect():
    assert not load.analyse(*load_data(rest_effect=0))[1]["has_effect"].any()


def test_rest_days_and_eve_values():
    runs, daily = load_data()
    data = load.before_run(runs, daily)
    assert data["local_date"].min() >= daily.index.min() + pd.Timedelta(days=42)
    row = data.iloc[10]
    eve = row["local_date"] - pd.Timedelta(days=1)
    assert row["tsb"] == daily.loc[eve, "tsb"]
    rested = daily.loc[row["local_date"] - pd.Timedelta(days=row["rest_days"]) : eve, "n_runs"]
    assert rested.sum() == 0 and len(rested) == row["rest_days"]


def test_run_quality_is_the_gap_to_the_model():
    seg = segments()
    seg["run_id"] = np.arange(len(seg)) // 5
    boosted = seg["run_id"] == 60
    seg.loc[boosted, "speed_mps"] *= 1.1
    quality = load.run_quality(seg).set_index("run_id")["quality_pct"]
    assert quality.idxmax() == 60
    assert quality[60] == pytest.approx(10, abs=1.0)


def long_run(run_id, late=1.0, speed_drop=0.0):
    """80 minutes with a cadence that follows speed, then a planted change in the last quarter."""
    t = np.arange(0, 4801, dtype=float)
    rng = np.random.default_rng(run_id)
    speed = np.repeat(3 + rng.normal(0, 0.1, 81), 60)[: len(t)] - speed_drop * (t >= 3600)
    cadence = 80 * np.exp(0.1 * (speed - 3)) * np.where(t >= 3600, late, 1.0)
    p = pd.DataFrame({"elapsed_s": t, "distance_m": np.append(0, np.cumsum(speed[:-1])), **dict.fromkeys(stride.MEASURES, 1.0)})
    return stride.quarter_minutes(p.assign(cadence=cadence)).assign(run_id=run_id)


def test_late_change_is_measured_at_equal_speed():
    slower = pd.concat([long_run(i, speed_drop=0.3) for i in range(3)])
    assert stride.late_change(slower, "cadence") == pytest.approx(0, abs=0.1)
    tired = pd.concat([long_run(i, late=0.97, speed_drop=0.3) for i in range(3)])
    assert stride.late_change(tired, "cadence") == pytest.approx(-3, abs=0.1)


def test_short_run_is_left_out():
    short = pd.DataFrame({"elapsed_s": [0.0, 10.0], "distance_m": [0.0, 30.0], **dict.fromkeys(stride.MEASURES, 1.0)})
    assert stride.quarter_minutes(short).empty


def test_shoe_effect_at_equal_distance_and_intensity():
    rng = np.random.default_rng(7)
    runs = pd.DataFrame({"gear": np.where(rng.random(80) < 0.3, "B", "A"), "distance_km": rng.uniform(5, 20, 80),
                         "avg_hr": rng.normal(160, 8, 80)})  # fmt: skip
    runs["quality_pct"] = 2 * (runs["gear"] == "B") + 0.1 * (runs["avg_hr"] - 160) + rng.normal(0, 0.2, 80)
    assert stride.shoe_effects(runs, ["A", "B"])[0] == pytest.approx(2, abs=0.2)


def test_best_only_line_removes_the_pull_of_slower_efforts():
    """One slower long effort per month lowers the line of study 2, and not the line of study 2b."""
    seg, hard, v1 = forecast_data()
    slow = hard.assign(vdot=hard["vdot"] - 6, run_id=hard["run_id"] + 100)
    both = pd.concat([hard, slow], ignore_index=True)
    origin = hard["month"].max()
    alone, mixed, best = (
        forecast.Forecaster(seg, h, v1, origin, b).times(5000, [3.3])[0]
        for h, b in ((hard, False), (both, False), (both, True))
    )
    assert best == pytest.approx(alone)
    assert mixed > alone + 30


def test_split_finds_which_of_ctl_and_atl_matters():
    runs, daily = load_data(rest_effect=0)
    data = load.before_run(runs, daily)
    data["quality_pct"] += 0.4 * data["ctl"]
    steps = load.quartile_steps(data, ["ctl", "atl"])
    ctl, atl = load.split_effects(data, steps)
    assert ctl == pytest.approx(0.4 * steps["ctl"], rel=0.25)
    assert abs(atl) < 0.5


def test_marathon_history_uses_data_up_to_each_month_end():
    from datetime import date, timedelta

    import pandas as pd

    from running.models.marathon import history, with_check

    days = [date(2026, 1, 5) + timedelta(days=7 * i) for i in range(16)]
    runs = pd.DataFrame({"date": days, "distance_km": 12.0})
    pace = {5000: 280, 10000: 290, 15000: 300, 21097.5: 310}
    rows = [(d, t, p * t / 1000 - i, True) for i, d in enumerate(days) for t, p in pace.items()
            if t < 15000 or d >= date(2026, 2, 1)]  # fmt: skip
    efforts = pd.DataFrame(rows, columns=["date", "target_m", "time_s", "is_hard"])
    table = history(runs, efforts, date(2026, 4, 20))
    assert list(table["month"].unique()) == [date(2026, m, 1) for m in (2, 3, 4)]  # January has no 15 km
    current = with_check(runs, efforts)[0]
    assert list(table[table["month"] == date(2026, 4, 1)]["marathon_s"]) == list(current["marathon_s"])
    assert table[table["month"] == date(2026, 2, 1)]["marathon_s"].min() > current["marathon_s"].min()
