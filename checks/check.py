"""Check your mission deliverables against the expected results.

Run it with: make check
It reads the CSV files you exported to data/exports/ and tells you what is
right and what is wrong, with a hint. It never prints the expected values,
so do not open expected.json unless you are really stuck.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "data" / "exports"
EXPECTED = json.loads((ROOT / "checks" / "expected.json").read_text())

OK, KO, SKIP = "✅", "❌", "⏸️ "
results: list[bool] = []


def report(passed: bool, message: str) -> None:
    results.append(passed)
    print(f"  {OK if passed else KO} {message}")


def read_export(name: str) -> pd.DataFrame | None:
    """Read a CSV whatever the separator and the decimal mark.

    Excel in French saves CSV files with ';' and decimal commas.
    """
    path = EXPORTS / name
    if not path.exists():
        return None
    df = pd.read_csv(path, sep=None, engine="python", encoding="utf-8-sig")
    df.columns = [c.strip().lower() for c in df.columns]
    for col in df.columns:
        if not pd.api.types.is_numeric_dtype(df[col]) and not pd.api.types.is_bool_dtype(df[col]):
            converted = pd.to_numeric(
                df[col].astype(str).str.replace(" ", "").str.replace(",", "."),
                errors="coerce",
            )
            # Only convert columns that are fully numeric once cleaned.
            if converted.notna().sum() == df[col].notna().sum():
                df[col] = converted
    return df


def require_columns(df: pd.DataFrame, columns: list[str]) -> bool:
    missing = [c for c in columns if c not in df.columns]
    report(not missing, f"colonnes attendues présentes {'' if not missing else f'(manquantes : {missing})'}")
    return not missing


def check_runs_clean() -> None:
    print("\nMission 2 : data/exports/runs_clean.csv (Power Query)")
    df = read_export("runs_clean.csv")
    if df is None:
        print(f"  {SKIP} fichier absent, mission pas encore rendue")
        return
    exp = EXPECTED["runs_clean"]
    cols = [
        "activity_id", "start_time", "name", "distance_km", "elapsed_time_s",
        "moving_time_s", "pace_s_per_km", "elevation_gain_m", "avg_hr", "max_hr",
        "avg_cadence_spm", "gear", "is_paused_a_lot",
    ]  # fmt: skip
    if not require_columns(df, cols):
        return

    n, n_exp = len(df), exp["row_count"]
    hint = "" if n == n_exp else f" ({'trop' if n > n_exp else 'pas assez'} de lignes, revois le filtre de type et la règle des 1 km)"
    report(n == n_exp, f"nombre de lignes{hint}")

    ids = set(df["activity_id"].astype("int64"))
    report(ids == set(exp["activity_ids"]), "les bons activity_id (ni doublon, ni oubli)")
    report(df["activity_id"].is_unique, "activity_id unique")

    dist_ok = abs(df["distance_km"].sum() - exp["total_distance_km"]) < 0.5
    report(dist_ok, "distance_km correcte" + ("" if dist_ok else " (vérifie l'unité : la source est en mètres)"))

    mov_ok = abs(df["moving_time_s"].sum() - exp["total_moving_time_s"]) < 60
    report(mov_ok, "moving_time_s correct" + ("" if mov_ok else " (prends 'Durée de déplacement', pas 'Temps écoulé')"))

    dates = pd.to_datetime(df["start_time"], errors="coerce")
    dates_ok = dates.notna().all() and dates.min().year == 2025 and dates.max().year == 2026
    report(dates_ok, "start_time convertie en vraie date" + ("" if dates_ok else " (vérifie la conversion des mois français et le format ISO à l'export)"))

    pace = df["moving_time_s"] / df["distance_km"]
    pace_ok = (abs(df["pace_s_per_km"] - pace) <= 2).all()
    report(pace_ok, "pace_s_per_km cohérente avec temps et distance")

    cad = df["avg_cadence_spm"].dropna()
    cad_ok = len(cad) > 0 and cad.between(120, 220).all()
    report(cad_ok, "avg_cadence_spm en pas par minute" + ("" if cad_ok else " (Strava compte un seul pied)"))

    flag = df["is_paused_a_lot"].astype(str).str.lower().isin(["true", "1", "vrai"])
    flag_exp = df["elapsed_time_s"] > 1.2 * df["moving_time_s"]
    report((flag == flag_exp).all(), "is_paused_a_lot correct")


def check_best_efforts() -> None:
    print("\nMission 4 : data/exports/best_efforts.csv (SQL)")
    df = read_export("best_efforts.csv")
    if df is None:
        print(f"  {SKIP} fichier absent, mission pas encore rendue")
        return
    if not require_columns(df, ["activity_id", "target_m", "time_s"]):
        return
    exp = pd.DataFrame(EXPECTED["best_efforts"]["records"])
    df["activity_id"] = df["activity_id"].astype("int64")
    df["target_m"] = df["target_m"].astype(float)

    dup = df.duplicated(["activity_id", "target_m"]).sum()
    report(dup == 0, "une seule ligne par (activity_id, target_m)" + ("" if dup == 0 else f" ({dup} doublons)"))

    merged = exp.merge(df, on=["activity_id", "target_m"], how="outer", suffixes=("_exp", ""), indicator=True)
    missing = (merged["_merge"] == "left_only").sum()
    extra = (merged["_merge"] == "right_only").sum()
    report(missing == 0, "aucun effort manquant" + ("" if missing == 0 else f" ({missing} manquants, une course trop courte ne doit pas sortir, mais une course assez longue si)"))
    report(extra == 0, "aucun effort en trop" + ("" if extra == 0 else f" ({extra} en trop, as-tu filtré sur les courses de runs_clean ?)"))

    both = merged[merged["_merge"] == "both"]
    close = (abs(both["time_s"] - both["time_s_exp"]) <= 1).mean() if len(both) else 0
    report(close == 1, f"temps exacts à 1 s près : {close:.0%} des lignes")
    if close < 1 and len(both):
        worst = both.assign(gap=both["time_s"] - both["time_s_exp"]).groupby("target_m")["gap"].apply(lambda s: (s.abs() > 1).sum())
        for target, n in worst[worst > 0].items():
            print(f"     {target:>8.0f} m : {n} lignes fausses")


def check_personal_records() -> None:
    print("\nMission 5 : data/exports/personal_records.csv (SQL)")
    df = read_export("personal_records.csv")
    if df is None:
        print(f"  {SKIP} fichier absent, mission pas encore rendue")
        return
    if not require_columns(df, ["target_m", "time_s"]):
        return
    exp = {r["target_m"]: r["time_s"] for r in EXPECTED["personal_records"]}
    got = dict(zip(df["target_m"].astype(float), df["time_s"].astype(float)))
    for target, time_s in exp.items():
        ok = target in got and abs(got[target] - time_s) <= 1
        report(ok, f"record {target / 1000:g} km")


def main() -> int:
    print("Correction automatique des missions")
    for check in (check_runs_clean, check_best_efforts, check_personal_records):
        try:
            check()
        except Exception as exc:  # noqa: BLE001
            # A badly formatted file should give a message, not a crash.
            report(False, f"fichier illisible ou colonne mal typée : {exc}")
    if not results:
        print("\nAucun livrable trouvé dans data/exports/. Commence par la mission 2.")
        return 0
    print(f"\nScore : {sum(results)}/{len(results)} contrôles réussis")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
