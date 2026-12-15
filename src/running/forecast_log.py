"""Append-only log of the daily forecasts of study 2b.

The log lives outside the database, so a rebuild cannot erase it. A copy sits with the raw data.
Each row ends with a hash of itself and of the row before, so a changed or removed row breaks the chain.
The copy catches what the chain cannot see: rows missing at the end, or a log written again from scratch.
"""

import hashlib
import io
import subprocess
from datetime import date
from pathlib import Path

import pandas as pd

from running import DATA, RAW, ROOT

PATH = DATA / "forecast_log" / "forecast_log.csv"
BACKUP = RAW / "forecast_log" / "forecast_log.csv"
COLUMNS = ["logged_on", "distance_m", "horizon", "target_month", "predicted_s", "r1_s", "r2_s"]
TRACKED = ROOT / "docs" / "forecast_log.csv"
HEADER = ",".join([*COLUMNS, "chain"]) + "\n"


def chain(previous: str, row: str) -> str:
    return hashlib.sha256(f"{previous}|{row}".encode()).hexdigest()[:16]


def problem(path: Path = PATH, backup: Path = BACKUP) -> str | None:
    """What is wrong with the log, or None when no past row changed."""
    if not path.exists():
        return "the forecast log is missing but its copy exists" if backup.exists() else None
    text = path.read_text(encoding="utf-8")
    if not text.startswith(HEADER) or not text.endswith("\n"):
        return "the forecast log has a damaged header or last row"
    previous = ""
    for number, line in enumerate(text.splitlines()[1:], 2):
        row, _, found = line.rpartition(",")
        if found != chain(previous, row):
            return f"the forecast log changed at line {number}"
        previous = found
    if backup.exists() and not text.startswith(backup.read_text(encoding="utf-8")):
        return "the forecast log lost or changed rows that are in its copy"
    return None


def committed_problem(path: Path = PATH, tracked: Path = TRACKED) -> str | None:
    """Every row of the last committed copy must still be there, unchanged, in the log and in the tracked copy."""
    name = tracked.relative_to(ROOT).as_posix()
    shown = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{name}"], capture_output=True, text=True)
    if shown.returncode:
        return None  # not committed yet
    for p in (path, tracked):
        if not p.exists() or not p.read_text(encoding="utf-8").startswith(shown.stdout):
            return f"{p.relative_to(ROOT)} lost or changed rows of the last commit of {name}"
    return None


def append(day: date, rows: list[tuple], path: Path = PATH, backup: Path = BACKUP) -> int:
    """Add the forecasts of one day, once. Returns the number of rows written."""
    if found := problem(path, backup):
        raise SystemExit(f"{found}. Nothing was written. Compare {path.name} with its copy in data/raw/forecast_log/.")
    for p in (path, backup):
        p.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(HEADER, encoding="utf-8")
    lines = path.read_text(encoding="utf-8").splitlines()[1:]
    new = []
    if not any(line.startswith(f"{day.isoformat()},") for line in lines):
        previous = lines[-1].rpartition(",")[2] if lines else ""
        for distance, horizon, month, *times in rows:
            row = ",".join([day.isoformat(), f"{distance:g}", str(horizon), f"{month:%Y-%m-%d}", *(f"{t:.1f}" for t in times)])
            previous = chain(previous, row)
            new.append(f"{row},{previous}\n")
        with path.open("a", encoding="utf-8") as f:
            f.write("".join(new))
    # The copy only ever gets the rows it does not have yet.
    known = backup.read_text(encoding="utf-8") if backup.exists() else ""
    with backup.open("a", encoding="utf-8") as f:
        f.write(path.read_text(encoding="utf-8")[len(known) :])
    return len(new)


def read(path: Path = PATH) -> pd.DataFrame:
    text = path.read_text(encoding="utf-8") if path.exists() else HEADER
    return pd.read_csv(io.StringIO(text), parse_dates=["logged_on", "target_month"], dtype={"chain": str})
