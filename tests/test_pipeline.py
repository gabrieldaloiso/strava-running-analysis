"""Scheduled refresh: one success per day. The steps are fake: no network, no data."""

from datetime import date, timedelta

import pytest

from running import pipeline


@pytest.fixture
def logs(monkeypatch, tmp_path):
    """Temporary logs folder, and a single step that always works."""
    folder = tmp_path / "logs"
    folder.mkdir()
    monkeypatch.setattr(pipeline, "LOGS", folder)
    monkeypatch.setattr(pipeline, "LAST_SUCCESS", folder / "last_success")
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(pipeline, "STEPS", [("fake", ["true"])])
    monkeypatch.setattr(pipeline, "network_up", lambda: True)
    return folder


def test_exits_at_once_after_a_success_today(logs, monkeypatch):
    (logs / "last_success").write_text(f"{date.today()}\n")
    monkeypatch.setattr(pipeline, "STEPS", [("fake", ["false"])])
    assert pipeline.main(scheduled=True) == 0
    assert [p.name for p in logs.iterdir()] == ["last_success"]


def test_runs_when_the_last_success_is_older(logs):
    (logs / "last_success").write_text(f"{date.today() - timedelta(days=1)}\n")
    assert pipeline.main(scheduled=True) == 0
    assert (logs / "last_success").read_text().strip() == str(date.today())


def test_a_failure_leaves_the_day_open(logs, monkeypatch):
    monkeypatch.setattr(pipeline, "STEPS", [("fake", ["false"])])
    assert pipeline.main(scheduled=True) == 1
    assert not (logs / "last_success").exists()
