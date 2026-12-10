"""Run the whole pipeline with one command (make refresh).

Steps run in order and the run stops at the first failure.
Each run writes logs/refresh-YYYY-MM-DD-HHMM.log.

--scheduled is used by the launchd agent:
- it skips the run if a run already succeeded today (logs/last_success)
- it waits for the network before the first step
- it executes the notebook to a copy in logs/notebook/, so no tracked file changes
- it shows a macOS notification on failure
"""

import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

from garmin_personal_api import DEFAULT_BASE_URL

from running import ROOT

LOGS = ROOT / "logs"
LAST_SUCCESS = LOGS / "last_success"
PY = ".venv/bin/python"
CELL_TIMEOUT_S = 300
NETWORK_WAIT_S = 300
NETWORK_EVERY_S = 30


def steps(scheduled: bool) -> list[tuple[str, list[str]]]:
    # Manual runs update the notebook in place. Scheduled runs write a copy in an ignored folder.
    notebook_out = (["--output", "02_modeling.ipynb", "--output-dir", str(LOGS / "notebook")]
                    if scheduled else ["--inplace"])
    return [
        ("garmin", [PY, "-m", "running.ingest.garmin"]),
        ("strava", [PY, "-m", "running.ingest.strava"]),
        ("weather", [PY, "-m", "running.ingest.weather"]),
        ("staging", [PY, "-m", "running.sql", "sql/10_staging.sql"]),
        ("core", [PY, "-m", "running.sql", "sql/20_core.sql"]),
        ("features", [PY, "-m", "running.features.build"]),
        ("marts", [PY, "-m", "running.sql", "sql/21_efforts.sql", "sql/30_marts.sql"]),
        ("notebook", [
            ".venv/bin/jupyter", "nbconvert", "--to", "notebook", "--execute", *notebook_out,
            f"--ExecutePreprocessor.timeout={CELL_TIMEOUT_S}",
            "--ExecutePreprocessor.kernel_name=python3",
            "notebooks/02_modeling.ipynb",
        ]),
        ("check", ["make", "check"]),
        ("publish", ["make", "publish"]),
    ]


def network_up() -> bool:
    """True when the Garmin API host resolves and answers. No key is sent."""
    try:
        urllib.request.urlopen(urllib.request.Request(DEFAULT_BASE_URL, method="HEAD"), timeout=10)
    except urllib.error.HTTPError:
        return True  # any HTTP answer means the network works
    except OSError:
        return False
    return True


def notify(message: str) -> None:
    script = f'display notification "{message}" with title "strava-running-analysis"'
    subprocess.run(["osascript", "-e", script], check=False)


def main(scheduled: bool) -> int:
    LOGS.mkdir(exist_ok=True)
    today = date.today().isoformat()
    log_path = LOGS / f"refresh-{datetime.now():%Y-%m-%d-%H%M}.log"

    with log_path.open("a", encoding="utf-8") as log:
        def out(line: str) -> None:
            print(line, end="", flush=True)
            log.write(line)
            log.flush()

        def fail(message: str, code: int) -> int:
            out(f"\n{message}\n")
            if scheduled:
                notify(message)
            print(f"log: {log_path}")
            return code

        if scheduled and LAST_SUCCESS.exists() and LAST_SUCCESS.read_text().strip() == today:
            out(f"{datetime.now():%Y-%m-%d %H:%M:%S} scheduled run skipped: already succeeded today\n")
            return 0

        out(f"refresh started {datetime.now():%Y-%m-%d %H:%M:%S} ({'scheduled' if scheduled else 'manual'})\n")

        if scheduled:
            deadline = time.monotonic() + NETWORK_WAIT_S
            while not network_up():
                if time.monotonic() >= deadline:
                    return fail("no network", 1)
                out(f"network not ready, retry in {NETWORK_EVERY_S} s\n")
                time.sleep(NETWORK_EVERY_S)
            out("network OK\n")

        plan = steps(scheduled)
        summary: list[str] = []
        for i, (name, cmd) in enumerate(plan, 1):
            out(f"\n=== step {i}/{len(plan)} {name}: {' '.join(cmd)}\n")
            start = time.monotonic()
            # Output goes to the console and to the log at the same time.
            proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True)
            for line in proc.stdout:
                out(line)
            code = proc.wait()
            duration = time.monotonic() - start
            result = "OK" if code == 0 else f"FAIL (exit code {code})"
            summary.append(f"{i}/{len(plan)} {name:<9} {duration:7.1f} s  {result}")
            out(f"=== {name}: {result} in {duration:.1f} s\n")
            if code != 0:
                out("\nSummary\n" + "\n".join(summary) + "\n")
                return fail(f"refresh failed at step {i}/{len(plan)} ({name}), exit code {code}", code)

        LAST_SUCCESS.write_text(today + "\n")
        out("\nSummary\n" + "\n".join(summary) + "\nrefresh OK\n")
    print(f"log: {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(scheduled="--scheduled" in sys.argv[1:]))
