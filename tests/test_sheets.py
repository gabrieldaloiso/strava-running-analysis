"""Google Sheets publish with a fake client. No network. All data are synthetic."""

import pytest

from running import sheets
from running.athlete import Athlete
from running.publish import PUBLIC_FILES

BODY = Athlete(hr_rest=33, hr_max=244, easy_below=0.7, hard_above=0.85)


class FakeSheet:
    def __init__(self, title):
        self.title, self.calls = title, []

    def __getattr__(self, method):
        return lambda *a, **k: self.calls.append((method, a, k))


class FakeBook:
    def __init__(self, titles):
        self.sheets = [FakeSheet(t) for t in titles]
        self.locale = None

    def update_locale(self, locale):
        self.locale = locale

    def worksheets(self):
        return list(self.sheets)

    def add_worksheet(self, title, rows, cols):
        self.sheets.append(FakeSheet(title))
        return self.sheets[-1]


def test_columns_are_typed_whole():
    assert sheets.column(["12", "-3.5", "1e3", ""]) == [12, -3.5, 1000.0, ""]
    assert sheets.column(["true", "", "false"]) == [True, "", False]
    assert sheets.column(["2026-12-01", ""]) == [46357, ""]
    assert sheets.column(["1", "2b"]) == ["1", "2b"]
    assert sheets.column(["6:29", ""]) == ["6:29", ""]


def test_tabs_are_cleared_and_rewritten():
    book = FakeBook(["Feuille 1", "load_monthly"])
    sheets.write(book, {"load_monthly": [["month", "n", "label"], ["2026-11-01", "4", "4:00"]],
                        "fitness_index": [["month", "pace_s_per_km"]]})  # fmt: skip
    assert book.locale == "en_US"
    assert [s.title for s in book.sheets] == ["Feuille 1", "load_monthly", "fitness_index"]
    calls = book.sheets[1].calls
    assert [c[0] for c in calls] == ["resize", "clear", "update", "freeze", "format"]
    assert calls[2][1] == ([["month", "n", "label"], [46327, 4, "4:00"]], "A1")
    assert calls[2][2] == {"value_input_option": "RAW"}
    assert calls[4][1] == ("A2:A2", sheets.DATE_FORMAT)
    assert book.sheets[2].calls[0] == ("resize", (), {"rows": 2, "cols": 2})
    assert book.sheets[0].calls == []


def test_unsafe_file_is_not_sent(tmp_path, monkeypatch):
    monkeypatch.setattr(sheets, "PUBLIC", tmp_path)
    for name in PUBLIC_FILES:
        (tmp_path / name).write_text("month,value\n2026-11-01,1\n")
    assert set(sheets.tabs(BODY)) == {n[:-4] for n in PUBLIC_FILES}
    (tmp_path / PUBLIC_FILES[0]).write_text("month,run_date\n2026-11-01,2026-11-07\n")
    with pytest.raises(SystemExit, match="run_date, date au jour"):
        sheets.tabs(BODY)
    (tmp_path / PUBLIC_FILES[0]).unlink()
    with pytest.raises(SystemExit, match="expected"):
        sheets.tabs(BODY)
