"""Refresh the whole pipeline with one command (make refresh).

Steps run in order and the run stops at the first failure.
Each run writes logs/refresh-YYYY-MM-DD-HHMM.log.
"""

import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = ".venv/bin/python"
CELL_TIMEOUT_S = 300

STEPS = [
    ("ingest", ["make", "ingest"]),
    ("build", ["make", "build"]),
    ("sql/02", [PY, "src/run_sql.py", "sql/02_clean_runs.sql"]),
    ("sql/03", [PY, "src/run_sql.py", "sql/03_best_efforts.sql"]),
    ("sql/04", [PY, "src/run_sql.py", "sql/04_records_progression.sql"]),
    ("notebook", [
        ".venv/bin/jupyter", "nbconvert", "--to", "notebook", "--execute", "--inplace",
        f"--ExecutePreprocessor.timeout={CELL_TIMEOUT_S}",
        "--ExecutePreprocessor.kernel_name=python3",
        "notebooks/02_modeling.ipynb",
    ]),
    ("check", ["make", "check"]),
]


def main() -> int:
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    log_path = log_dir / f"refresh-{datetime.now():%Y-%m-%d-%H%M}.log"
    summary: list[str] = []

    with log_path.open("a", encoding="utf-8") as log:
        def out(line: str) -> None:
            print(line, end="", flush=True)
            log.write(line)

        out(f"refresh started {datetime.now():%Y-%m-%d %H:%M:%S}\n")
        for i, (name, cmd) in enumerate(STEPS, 1):
            out(f"\n=== step {i}/{len(STEPS)} {name}: {' '.join(cmd)}\n")
            start = time.monotonic()
            # Output goes to the console and to the log at the same time.
            proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
            for line in proc.stdout:
                out(line)
            code = proc.wait()
            duration = time.monotonic() - start
            result = "OK" if code == 0 else f"FAIL (exit code {code})"
            summary.append(f"{i}/{len(STEPS)} {name:<9} {duration:7.1f} s  {result}")
            out(f"=== {name}: {result} in {duration:.1f} s\n")
            if code != 0:
                out(f"\nrefresh failed at step {i}/{len(STEPS)} ({name}), exit code {code}\n")
                out("\nSummary\n" + "\n".join(summary) + "\n")
                print(f"log: {log_path}")
                return code
        out("\nSummary\n" + "\n".join(summary) + "\nrefresh OK\n")
    print(f"log: {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
