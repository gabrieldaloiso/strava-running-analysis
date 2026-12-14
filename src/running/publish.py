"""Copy the pipeline exports to the folder read by Power BI (make publish).

The target folder is PUBLISH_DIR in the .env file at the repo root.
Each file is written to a temporary name, then renamed, so a reader never sees a half written file.
"""

import os
import shutil
import sys
import unicodedata
from pathlib import Path

import duckdb

from running import EXPORTS, ROOT

# Fixed lists on purpose, so a stray file in data/exports is never published.
# Written by sql/30_marts.sql and by the marathon model.
BASE_MARTS = [
    "runs_clean", "best_efforts", "personal_records", "monthly_best",
    "pr_progression", "pr_progression_reliable", "marathon_scenarios",
]  # fmt: skip
# Results of the studies, exported as they are in the marts schema.
STUDY_MARTS = [
    "study_results", "fitness_index", "performance_forecasts", "forecast_backtest", "forecast_backtest_2b",
    "forecast_log", "long_run_drift", "intensity_monthly", "run_quality", "load_effects",
    "stride_late_change", "shoe_effects",
]  # fmt: skip
FILES = [f"{name}.csv" for name in BASE_MARTS + STUDY_MARTS]


def export(con: duckdb.DuckDBPyConnection) -> None:
    """Write the study marts to data/exports as standard CSV."""
    for name in STUDY_MARTS:
        con.execute(f"COPY marts.{name} TO '{EXPORTS / name}.csv' (HEADER)")


def header(name: str) -> str:
    with (EXPORTS / name).open(encoding="utf-8") as f:
        return f.readline().strip().replace(",", ", ")


def read_env(path: Path) -> dict[str, str]:
    """Read KEY=VALUE lines. Comments and blank lines are skipped."""
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                env[key.strip()] = value.strip().strip("'\"")
    return env


def main() -> int:
    raw = read_env(ROOT / ".env").get("PUBLISH_DIR")
    if not raw:
        print("PUBLISH_DIR missing: copy .env.example to .env and set PUBLISH_DIR", file=sys.stderr)
        return 2
    # macOS stores the OneDrive folder name in NFC. The value may come in NFD from a paste.
    target = Path(unicodedata.normalize("NFC", os.path.expanduser(raw)))
    if not target.parent.is_dir():
        print(f"parent folder of PUBLISH_DIR not found (is OneDrive running?): {target.parent}", file=sys.stderr)
        return 2

    missing = [name for name in FILES if not (EXPORTS / name).exists()]
    if missing:
        print(f"exports missing, run make refresh first: {missing}", file=sys.stderr)
        return 1

    target.mkdir(exist_ok=True)
    for name in FILES:
        tmp = target / f".{name}.tmp"
        shutil.copyfile(EXPORTS / name, tmp)
        os.replace(tmp, target / name)
        print(f"published {name}: {header(name)}")
    print(f"{len(FILES)} files published to {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
