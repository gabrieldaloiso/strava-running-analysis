"""Run SQL files on the project database.

Usage: python src/run_sql.py sql/02_clean_runs.sql [more files]
Paths inside the SQL files are relative to the repo root.
"""

import os
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def main(files: list[str]) -> int:
    os.chdir(ROOT)
    # A lock error here means another process, such as the DuckDB UI, has the database open.
    con = duckdb.connect("data/strava.duckdb")
    try:
        for name in files:
            print(f"running {name}")
            con.execute(Path(name).read_text(encoding="utf-8"))
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python src/run_sql.py FILE.sql [FILE.sql ...]")
    sys.exit(main(sys.argv[1:]))
