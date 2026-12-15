"""Append-only log of forecasts. All data are synthetic."""

from datetime import date

import pandas as pd
import pytest

from running import forecast_log as fl
from running.models import corrected

DAY = date(2026, 12, 20)
ROWS = [(5000, 1, date(2027, 1, 1), 1200.0, 1180.0, 1190.0), (5000, 2, date(2027, 2, 1), 1190.0, 1180.0, 1190.0)]


@pytest.fixture
def files(tmp_path):
    paths = tmp_path / "log.csv", tmp_path / "raw" / "log.csv"
    assert fl.append(DAY, ROWS, *paths) == 2
    return paths


def test_log_grows_once_a_day(files):
    before = files[0].read_text()
    assert fl.append(DAY, ROWS, *files) == 0
    assert fl.append(date(2026, 12, 21), ROWS, *files) == 2
    assert files[0].read_text().startswith(before)
    assert files[0].read_text() == files[1].read_text()
    assert fl.problem(*files) is None


@pytest.mark.parametrize("damage", [
    lambda t: t.replace("1200.0", "1100.0"),
    lambda t: "\n".join(line for i, line in enumerate(t.splitlines()) if i != 1) + "\n",
    lambda t: "\n".join(t.splitlines()[:-1]) + "\n",
    lambda t: t[:-5],
])  # fmt: skip
def test_any_change_is_found_and_blocks_the_log(files, damage):
    files[0].write_text(damage(files[0].read_text()))
    assert fl.problem(*files)
    with pytest.raises(SystemExit):
        fl.append(date(2026, 12, 21), ROWS, *files)


def test_log_rewritten_from_scratch_is_found(files):
    files[0].unlink()
    assert fl.problem(*files)
    other = files[0].with_name("other.csv")
    fl.append(DAY, [(5000, 1, date(2027, 1, 1), 1.0, 1.0, 1.0)], other, files[0].with_name("copy.csv"))
    assert fl.problem(other, files[1])


def test_copy_left_behind_by_a_crash_catches_up(files):
    old_copy = files[1].read_text()
    fl.append(date(2026, 12, 21), ROWS, *files)
    files[1].write_text(old_copy)
    assert fl.problem(*files) is None
    fl.append(date(2026, 12, 21), ROWS, *files)
    assert files[0].read_text() == files[1].read_text()


def test_prospective_tests_keep_the_last_forecast_of_the_month_and_new_efforts_only():
    log = pd.DataFrame({
        "logged_on": pd.to_datetime(["2026-12-20", "2026-12-31", "2027-01-05"]), "distance_m": 5000.0, "horizon": 1,
        "target_month": pd.to_datetime(["2027-01-01", "2027-01-01", "2027-02-01"]),
        "predicted_s": [1300.0, 1210.0, 1250.0], "r1_s": 1180.0, "r2_s": 1190.0,
    })  # fmt: skip
    hard = pd.DataFrame({"run_id": [1, 2], "target_m": 5000.0, "time_s": [1200.0, 1200.0],
                         "date": [date(2026, 12, 14), date(2027, 1, 10)]})  # fmt: skip
    hard["month"] = pd.to_datetime(hard["date"]).dt.to_period("M").dt.to_timestamp()
    hard["week"] = pd.to_datetime(hard["date"])
    tests = corrected.prospective_tests(log, hard)
    assert tests[["run_id", "err_s", "err_r1_s", "err_r2_s"]].to_numpy().tolist() == [[2, 10, 20, 10]]


def test_official_verdict():
    assert corrected.official_verdict({"n": 0}) == "en cours, 0 effort sur 8"
    assert corrected.official_verdict({"n": 7}) == "en cours, 7 efforts sur 8"
    assert corrected.official_verdict({"n": 8, "value": 9, "r1": 10, "r2": 10}) == "validé"


def test_committed_rows_must_stay(tmp_path, monkeypatch):
    log = tmp_path / "log.csv"
    shown = fl.HEADER + "2026-12-14,5000,1,2027-01-01,1.0,1.0,1.0,abc\n"
    monkeypatch.setattr(fl.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0, "stdout": shown})())
    log.write_text(shown + "2026-12-15,5000,1,2027-01-01,1.0,1.0,1.0,def\n")
    copy = tmp_path / "copy.csv"
    copy.write_text(log.read_text())
    monkeypatch.setattr(fl, "ROOT", tmp_path)
    assert fl.committed_problem(log, copy) is None
    copy.write_text(shown.replace("1.0,1.0,1.0", "2.0,1.0,1.0"))
    assert fl.committed_problem(log, copy)
