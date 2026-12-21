"""README.md from docs/README.template.md and the collected numbers. Every {{key}} must be filled, or the report stops."""

import re
from datetime import date

from running import ROOT
from running.models.common import fmt_time

TEMPLATE = ROOT / "docs" / "README.template.md"
TABLEAU_URL = "https://public.tableau.com/app/profile/gabriel.daloiso/viz/Progressionrunning/PageRecords"
MONTH_NAMES = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
               "novembre", "décembre")  # fmt: skip


def race_time(seconds: float) -> str:
    """m:ss under one hour, h:mm:ss above."""
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else fmt_time(s)


def spoken(seconds: float) -> str:
    """38 s under one minute, 2 min 56 s above."""
    s = int(round(seconds))
    return f"{s} s" if s < 60 else f"{s // 60} min {s % 60:02d} s"


def month_name(iso: str) -> str:
    d = date.fromisoformat(f"{iso}-01" if len(iso) == 7 else iso)
    return f"{MONTH_NAMES[d.month - 1]} {d.year}"


def table(header: list[str], rows: list[list[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)


def period_months(first: str, last: str) -> int:
    """Calendar months from the first run to the last one, both included."""
    a, b = date.fromisoformat(first), date.fromisoformat(last)
    return (b.year - a.year) * 12 + b.month - a.month + 1


def values(d: dict) -> dict[str, str]:
    """Text of every key of the template."""
    kpis, ends = d["overview"], d["fitness_ends"]
    start = {r["distance_label"]: r for r in d["first_records"]}
    marathon = next(s for s in d["scenarios"] if s["target"] == "Marathon")
    errors = next(e for e in d["past_errors_2"] if e["distance_m"] == 5000)
    return {
        "period_months": str(period_months(d["first_month"], d["last_month"])),
        "total_km": f"{round(kpis['total_km']):,}".replace(",", " "),
        "n_runs": str(kpis["n_runs"]),
        "first_month": month_name(d["first_month"]),
        "last_month": month_name(d["last_month"]),
        "records_table": table(["Distance", "Au départ", "Record actuel", "Allure du record"], [
            [r["distance_label"],
             f"{race_time(start[r['distance_label']]['time_s'])} ({month_name(start[r['distance_label']]['month'])})",
             f"{race_time(r['time_s'])} ({month_name(r['month'])})", f"{race_time(r['pace_s'])} /km"] for r in d["records"]
        ]),
        "scenarios_table": table(["Distance", "Prudent", "Réaliste", "Optimiste", "Record"], [
            [s["target"], *(s[f"{c}_label"] or "–" for c in ("prudent", "realiste", "optimiste", "record"))] for s in d["scenarios"]
        ]),
        **{f"marathon_{c}": marathon[f"{c}_label"] for c in ("prudent", "realiste", "optimiste")},
        "error_model_5k": spoken(errors["method_s"]),
        "error_record_5k": spoken(errors["r1_s"]),
        "pace150_first": kpis["pace150_first_label"],
        "pace150_last": kpis["pace150_last_label"],
        "pace150_first_month": month_name(ends["first"]["from"]),
        "pace150_last_month": month_name(ends["last"]["to"]),
        "n_checks": str(d["n_checks"]),
        "n_tests": str(d["n_tests"]),
        "tableau_url": TABLEAU_URL,
    }  # fmt: skip


def render(template: str, d: dict) -> str:
    """Template with every key filled. Stops on a key that has no value or a brace left over."""
    filled = values(d)
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", template)) - filled.keys())
    if missing:
        raise SystemExit(f"README template keys without a value: {', '.join(missing)}")
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: filled[m.group(1)], template)
    if "{{" in text or "}}" in text:
        raise SystemExit("README still has {{ or }} after rendering.")
    return text
