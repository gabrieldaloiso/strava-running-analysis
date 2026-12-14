"""Write the result sections, the figures and docs/results.json from the marts: make report"""

import json
import re
import sys

import duckdb

from running import DB_PATH, ROOT, athlete
from running.report import fiches, figures
from running.report.collect import collect

RESULTS = ROOT / "docs" / "results.json"


def check_private(text: str, body: athlete.Athlete) -> None:
    """Stop before writing if a resting or max heart rate is in the text."""
    for value in (body.hr_rest, body.hr_max):
        if re.search(rf"(?<![\d,.]){value:g}\s*bpm", text) or re.search(r"hr_rest|hr_max", text):
            raise SystemExit("The report would show a resting or max heart rate. Nothing was written.")


def main() -> int:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        data = collect(con)
    texts = {fiches.FOLDER / name: fiches.fill((fiches.FOLDER / name).read_text(encoding="utf-8"), write(data), data["data_until"])
             for name, write in fiches.SHEETS.items()}  # fmt: skip
    texts[RESULTS] = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    check_private("\n".join(texts.values()), athlete.load())
    for path, text in texts.items():
        path.write_text(text, encoding="utf-8")
        print(f"written {path.relative_to(ROOT)}")
    figures.draw(data)
    print(f"figures written in {figures.FOLDER.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
