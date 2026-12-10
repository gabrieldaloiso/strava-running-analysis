"""Copy the pipeline exports to the folder read by Power BI (make publish).

The target folder is PUBLISH_DIR in the .env file at the repo root.
Each file is written to a temporary name, then renamed, so a reader never sees a half written file.
"""

import os
import shutil
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "data" / "exports"

# Fixed list on purpose, so a stray file in data/exports is never published.
FILES = [
    "runs_clean.csv",
    "best_efforts.csv",
    "personal_records.csv",
    "monthly_best.csv",
    "pr_progression.csv",
    "pr_progression_reliable.csv",
    "marathon_scenarios.csv",
    "progression_forecasts.csv",
]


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
        print(f"published {name}")
    print(f"{len(FILES)} files published to {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
