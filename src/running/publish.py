"""Copy the pipeline exports to the folder read by Tableau and Power BI (make publish).

The target folder is PUBLISH_DIR in the .env file at the repo root. PUBLISH_DIR/public/ gets only monthly
or fully aggregated marts: no run row, no day or time of a run, no heart rate limit.
Each file is written to a temporary name, then renamed, so a reader never sees a half written file.
"""

import os
import re
import shutil
import sys
import unicodedata
from pathlib import Path

import duckdb

from running import EXPORTS, ROOT
from running.models.stride import MEASURES

# Fixed lists on purpose, so a stray file in data/exports is never published.
# Written by sql/30_marts.sql and by the marathon model.
BASE_MARTS = [
    "runs_clean", "best_efforts", "personal_records", "monthly_best",
    "pr_progression", "pr_progression_reliable", "marathon_scenarios",
]  # fmt: skip
# Exported by export(), with a French label column for each code column.
STUDY_MARTS = [
    "study_results", "fitness_index", "performance_forecasts", "forecast_backtest", "forecast_backtest_2b",
    "forecast_log", "long_run_drift", "intensity_monthly", "run_quality", "load_effects",
    "stride_late_change", "shoe_effects", "load_monthly",
]  # fmt: skip
FILES = [f"{name}.csv" for name in BASE_MARTS + STUDY_MARTS]

PUBLIC = EXPORTS / "public"
# Public subset: one row per month or fully aggregated. None means the full export query.
PUBLIC_SQL = {
    "fitness_index": None,
    "intensity_monthly": None,
    "study_results": None,
    "personal_records": """
        SELECT target_m, marts.distance_label(target_m) AS distance_label, min(time_s) AS time_s,
               round(min(time_s) / (target_m / 1000)) AS pace_s_per_km,
               CAST(date_trunc('month', arg_min(run_date, time_s)) AS DATE) AS month
        FROM marts.best_efforts WHERE distance_source <> 'haversine' GROUP BY target_m ORDER BY target_m""",
    "marathon_scenarios": "SELECT * FROM marts.marathon_scenarios",
    "performance_forecasts": None,
    "load_monthly": None,
    "marathon_scenarios_monthly": """
        SELECT month, scenario, scenario_order, marathon_s, marts.clock(marathon_s) AS marathon_label,
               round(marathon_s / 3600, 3) AS marathon_h, marts.clock(marathon_s / 42.195) AS pace_label,
               riegel_perso_s, marts.clock(riegel_perso_s) AS riegel_perso_label
        FROM marts.marathon_scenarios_monthly ORDER BY month, scenario_order""",
    # Reliable record to date at the end of each month, from the first month with an effort to the current month.
    "record_progression_monthly": """
        WITH best AS (
            SELECT CAST(target_m AS DOUBLE) AS target_m, CAST(date_trunc('month', run_date) AS DATE) AS month,
                   min(time_s) AS best
            FROM marts.best_efforts WHERE distance_source <> 'haversine' GROUP BY ALL),
        grid AS (
            SELECT target_m, CAST(unnest(generate_series(min(month), date_trunc('month', current_date),
                                                         INTERVAL 1 MONTH)) AS DATE) AS month
            FROM best GROUP BY target_m),
        progression AS (
            SELECT g.target_m, g.month, b.best,
                   min(b.best) OVER (PARTITION BY g.target_m ORDER BY g.month) AS record_s,
                   min(b.best) OVER (PARTITION BY g.target_m ORDER BY g.month
                                     ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS before
            FROM grid g LEFT JOIN best b USING (target_m, month))
        SELECT month, target_m, marts.distance_label(target_m) AS distance_label, record_s,
               marts.clock(record_s) AS record_label, round(record_s / (target_m / 1000) / 60, 2) AS pace_min,
               marts.clock(record_s / (target_m / 1000)) AS pace_label,
               coalesce(best < before, before IS NULL) AS is_new_record
        FROM progression ORDER BY target_m, month""",
}  # fmt: skip
PUBLIC_FILES = [f"{name}.csv" for name in PUBLIC_SQL]
# Marts with paces or times in seconds. Their CSV get readable columns at the end, in both folders.
TIMED = ["fitness_index", "performance_forecasts", "personal_records", "marathon_scenarios"]

LABELS = {
    "device": ("device_label", {"phone": "Apple Watch SE 3 (Strava)", "fr165": "Garmin Forerunner 165"}),
    "factor": ("factor_label", {"tsb": "Fraîcheur (TSB)", "rest": "Jours de repos", "acwr": "Rapport aigu sur chronique"}),
    "measure": ("measure_label", MEASURES),
    "study": ("study_label", {"1": "Forme", "2": "Prévisions", "2b": "Prévisions corrigées", "3": "Endurance",
                              "4": "Charge et récupération", "5": "Foulée et chaussures"}),
}  # fmt: skip
MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
          "novembre", "décembre")  # fmt: skip
# A day written as dd/mm/yyyy or dd/mm, with the word before it. mm/yyyy is a month and stays.
DAY = re.compile(r"\b(?:(du|au|le) )?(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b(?!/)")
PREPOSITION = {"du": "de", "au": "jusqu'à", "le": "en"}


# Columns that would give a run, a day or a heart rate limit in the public subset.
PUBLIC_FORBIDDEN = {"run_id", "activity_id", "garmin_activity_id", "start_time", "local_date", "run_date", "day",
                    "logged_on", "hr_rest", "hr_max", "easy_below", "hard_above", "avg_hr", "max_hr"}  # fmt: skip
TIME_OF_DAY = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:")
ISO_DAY = re.compile(r"\b\d{4}-\d{2}-(\d{2})\b")


def public_problems(text: str, body) -> list[str]:
    """What makes a public CSV text unfit to publish. body holds the heart rate limits (running.athlete)."""
    problems = sorted(set(text.splitlines()[0].split(",")) & PUBLIC_FORBIDDEN)
    if TIME_OF_DAY.search(text):
        problems.append("heure")
    if any(day != "01" for day in ISO_DAY.findall(text)) or DAY.search(text):
        problems.append("date au jour près")
    if re.search(rf"(?<![\d.,])(?:{body.hr_rest:g}|{body.hr_max:g})(?:\.0)?\s*bpm", text):
        problems.append("cardio de repos ou max")
    return problems


def month_only(text: str) -> str:
    """Text where every day date becomes its month, for the public subset."""

    def month(m: re.Match) -> str:
        name = MONTHS[int(m[3]) - 1] + (f" {m[4]}" if m[4] else "")
        word = PREPOSITION.get(m[1], "")
        return f"d'{name}" if word == "de" and name[0] in "ao" else f"{word} {name}".strip()

    return DAY.sub(month, text)


def labelled(con: duckdb.DuckDBPyConnection, table: str) -> str:
    """Query of a mart with a French label column at the end for each code column."""
    columns = [c for (c,) in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'marts' AND table_name = ? "
        "ORDER BY ordinal_position", [table]).fetchall()]  # fmt: skip
    extra = []
    for c in columns:
        if c in ("distance_m", "target_m") and "distance_label" not in columns:
            extra.append(f"marts.distance_label({c}) AS distance_label")
        if c == "distance_source":
            extra.append("marts.distance_source_label(distance_source) AS distance_source_label")
        if c in LABELS:
            name, values = LABELS[c]
            cases = " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in values.items())
            extra.append(f"CASE CAST({c} AS VARCHAR) {cases} END AS {name}")
    return f"SELECT *{''.join(', ' + e for e in extra)} FROM marts.{table}"


def add_clock(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    """Add pace in decimal minutes and m:ss labels at the end of a CSV. The other columns stay as text, unchanged."""
    columns = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_csv('{path}', all_varchar = true)").fetchall()]
    extra = []
    for c in columns:
        value = f"CAST({c} AS DOUBLE)"
        if c.endswith("_s_per_km") and f"{c[:-9]}_label" not in columns:
            extra += [f"round({value} / 60, 2) AS {c[:-9]}_min", f"marts.clock({value}) AS {c[:-9]}_label"]
        elif c.endswith("_s") and f"{c[:-2]}_label" not in columns:
            extra.append(f"marts.clock({value}) AS {c[:-2]}_label")
    if extra:
        # Read in full before writing, because the file is written over.
        con.execute(f"CREATE OR REPLACE TEMP TABLE timed AS SELECT *, {', '.join(extra)} FROM read_csv('{path}', all_varchar = true)")
        con.execute(f"COPY timed TO '{path}' (HEADER)")
        con.execute("DROP TABLE timed")


def export(con: duckdb.DuckDBPyConnection) -> None:
    """Write the study marts and the public subset to data/exports as standard CSV."""
    for name in STUDY_MARTS:
        con.execute(f"COPY ({labelled(con, name)}) TO '{EXPORTS / name}.csv' (HEADER)")
    PUBLIC.mkdir(exist_ok=True)
    for name, sql in PUBLIC_SQL.items():
        df = con.execute(sql or labelled(con, name)).df()
        for c in df.select_dtypes("datetime").columns:
            df[c] = df[c].dt.date  # pandas reads DATE as a timestamp
        for c in df.select_dtypes(["object", "string"]).columns:
            df[c] = df[c].map(lambda v: month_only(v) if isinstance(v, str) else v)
        con.register("public_df", df)
        con.execute(f"COPY (SELECT * FROM public_df) TO '{PUBLIC / name}.csv' (HEADER)")
        con.unregister("public_df")
    for name in TIMED:
        for folder in (EXPORTS, PUBLIC):
            add_clock(con, folder / f"{name}.csv")


def header(path: Path) -> str:
    with path.open(encoding="utf-8") as f:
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

    missing = [n for n in FILES if not (EXPORTS / n).exists()]
    missing += [f"public/{n}" for n in PUBLIC_FILES if not (PUBLIC / n).exists()]
    if missing:
        print(f"exports missing, run make refresh first: {missing}", file=sys.stderr)
        return 1

    for source, folder, names in ((EXPORTS, target, FILES), (PUBLIC, target / "public", PUBLIC_FILES)):
        folder.mkdir(exist_ok=True)
        for name in names:
            tmp = folder / f".{name}.tmp"
            shutil.copyfile(source / name, tmp)
            os.replace(tmp, folder / name)
            print(f"published {folder.relative_to(target)}/{name}: {header(source / name)}".replace("./", ""))
    print(f"{len(FILES)} files published to {target}, {len(PUBLIC_FILES)} to {target / 'public'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
