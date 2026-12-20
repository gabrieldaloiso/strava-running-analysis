"""Network retry of the Garmin and Google Sheets steps. Everything is mocked: no network, no wait."""

import pytest
import requests

from running import net, sheets
from running.ingest import garmin


class Flaky:
    """Raises the given errors one call after the other, then returns a value."""

    def __init__(self, *errors, value="done"):
        self.errors, self.value, self.calls = list(errors), value, 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return self.value


@pytest.fixture
def waits(monkeypatch):
    out = []
    monkeypatch.setattr(net.time, "sleep", out.append)
    return out


@pytest.mark.parametrize("error", [requests.ReadTimeout(), requests.ConnectionError(), net.TransportError()])
def test_failure_then_success(waits, error):
    fn = Flaky(error)
    assert net.retry_once(fn) == "done"
    assert fn.calls == 2 and waits == [60]


def test_second_failure_is_raised(waits):
    fn = Flaky(requests.ReadTimeout(), requests.ReadTimeout())
    with pytest.raises(requests.ReadTimeout):
        net.retry_once(fn)
    assert fn.calls == 2


def test_other_errors_are_not_retried(waits):
    fn = Flaky(ValueError())
    with pytest.raises(ValueError):
        net.retry_once(fn)
    assert fn.calls == 1 and not waits


def test_garmin_stops_before_staging_after_two_failures(waits, monkeypatch, tmp_path):
    fetch = Flaky(requests.ReadTimeout(), requests.ReadTimeout())
    monkeypatch.setattr(garmin, "fetch", fetch)
    monkeypatch.setattr(garmin, "STAGING", tmp_path / "staging")
    with pytest.raises(requests.ReadTimeout):
        garmin.main()
    assert fetch.calls == 2 and not (tmp_path / "staging").exists()


@pytest.mark.parametrize("n_failures, code", [(1, 0), (2, 1)])
def test_sheets_retries_once(waits, monkeypatch, n_failures, code):
    send = Flaky(*[requests.ConnectionError("reset")] * n_failures)
    monkeypatch.setattr(sheets, "read_env", lambda path: {"GOOGLE_SA_KEY": "key", "PUBLIC_SHEET_ID": "id"})
    monkeypatch.setattr(sheets.athlete, "load", lambda: None)
    monkeypatch.setattr(sheets, "tabs", lambda body: {})
    monkeypatch.setattr(sheets, "send", send)
    assert sheets.main() == code
    assert send.calls == 2
