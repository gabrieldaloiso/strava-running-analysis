"""Write the result sections, the figures and docs/results.json from the marts: make report"""

import json
import re
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import duckdb

from running import DB_PATH, ROOT, athlete, forecast_log
from running.report import fiches, figures, readme
from running.report.collect import collect

RESULTS = ROOT / "docs" / "results.json"
PREREGISTRATION = "docs: pre-register v2 studies and architecture"


def run(*command: str) -> str:
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    return done.stdout


def project_facts() -> dict:
    """Pre-registration commit, number of checks and of tests. Stops when a check fails."""
    found = run("git", "log", "--fixed-strings", f"--grep={PREREGISTRATION}", "--format=%h %as %s").splitlines()
    commit = [line.split(" ", 2) for line in found if line.endswith(f" {PREREGISTRATION}")]
    if not commit:
        raise SystemExit(f"No commit named: {PREREGISTRATION}")
    score = re.search(r"Score : (\d+)/(\d+)", run(sys.executable, "checks/check.py"))
    if not score or score[1] != score[2]:
        raise SystemExit("make check does not pass. Nothing was written.")
    tests = re.search(r"(\d+) tests? collected", run(sys.executable, "-m", "pytest", "--collect-only", "-q"))
    if not tests:
        raise SystemExit("Could not count the tests.")
    return {"report_date": datetime.now(ZoneInfo("Europe/Paris")).date().isoformat(),
            "preregistration": {"commit": commit[-1][0], "date": commit[-1][1]},
            "n_checks": int(score[2]), "n_tests": int(tests[1])}  # fmt: skip


def check_private(text: str, body: athlete.Athlete) -> None:
    """Stop before writing if a resting or max heart rate is in the text."""
    for value in (body.hr_rest, body.hr_max):
        if re.search(rf"(?<![\d,.]){value:g}\s*bpm", text) or re.search(r"hr_rest|hr_max", text):
            raise SystemExit("The report would show a resting or max heart rate. Nothing was written.")


def main() -> int:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        data = collect(con)
    data.update(project_facts())
    texts = {fiches.FOLDER / name: fiches.fill((fiches.FOLDER / name).read_text(encoding="utf-8"), write(data), data["data_until"])
             for name, write in fiches.SHEETS.items()}  # fmt: skip
    texts[ROOT / "README.md"] = readme.render(readme.TEMPLATE.read_text(encoding="utf-8"), data)
    texts[forecast_log.TRACKED] = forecast_log.PATH.read_text(encoding="utf-8")
    texts[RESULTS] = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    check_private("\n".join(texts.values()), athlete.load())
    if found := forecast_log.committed_problem():
        raise SystemExit(f"{found}. Nothing was written.")
    for path, text in texts.items():
        path.write_text(text, encoding="utf-8")
        print(f"written {path.relative_to(ROOT)}")
    figures.draw(data)
    print(f"figures written in {figures.FOLDER.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
