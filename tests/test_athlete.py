"""Local physiology file. Values are invented."""

import pytest

from running import ROOT, athlete


def test_example_file_is_valid():
    assert athlete.load(ROOT / "config" / "athlete.example.csv").hr_max == 190


def test_missing_file_gives_a_clear_message(tmp_path):
    with pytest.raises(SystemExit, match="athlete.example.csv"):
        athlete.load(tmp_path / "athlete.csv")


def test_errors_never_show_the_values(tmp_path):
    path = tmp_path / "athlete.csv"
    path.write_text("parameter,value\nhr_rest,199\nhr_max,61\neasy_below,0.8\nhard_above,0.9\n")
    with pytest.raises(SystemExit) as error:
        athlete.load(path)
    assert "199" not in str(error.value) and "61" not in str(error.value)
