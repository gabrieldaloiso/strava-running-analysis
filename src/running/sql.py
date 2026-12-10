"""Run SQL files on the project database.

Usage: python -m running.sql sql/20_core.sql [more files]
Paths inside the SQL files are relative to the repo root.
"""

import os
import sys
from pathlib import Path

import duckdb

from running import DB_PATH, ROOT


def run(files: list[str]) -> None:
    os.chdir(ROOT)
    # A lock error here means another process, such as the DuckDB UI, has the database open.
    with duckdb.connect(str(DB_PATH)) as con:
        for name in files:
            print(f"running {name}")
            con.execute(Path(name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python -m running.sql FILE.sql [FILE.sql ...]")
    run(sys.argv[1:])
