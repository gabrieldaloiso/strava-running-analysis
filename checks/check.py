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

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "data" / "exports"
DB_PATH = ROOT / "data" / "strava.duckdb"
EXCLUDED = ROOT / "config" / "excluded_activities.csv"
EXPECTED = json.loads((ROOT / "checks" / "expected.json").read_text())

OK, KO, SKIP, WARN = "✅", "❌", "⏸️ ", "⚠️ "
results: list[bool] = []
warnings: list[str] = []


def report(passed: bool, message: str) -> None:
    results.append(passed)
    print(f"  {OK if passed else KO} {message}")


def warn(message: str) -> None:
    """Print a warning. It is not counted in the score and never fails make check."""
    warnings.append(message)
    print(f"  {WARN} {message}")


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


def excluded_ids() -> set[int]:
    """Ids removed by the known data fixes in config/excluded_activities.csv."""
    return set(pd.read_csv(EXCLUDED)["activity_id"].astype("int64"))


def garmin_only_ids() -> set[int]:
    """Ids of the Garmin only runs. expected.json only knows Strava efforts."""
    if not DB_PATH.exists():
        return set()
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        rows = con.execute("SELECT activity_id FROM runs_clean WHERE source = 'garmin'").fetchall()
    return {r[0] for r in rows}


def require_columns(df: pd.DataFrame, columns: list[str]) -> bool:
    missing = [c for c in columns if c not in df.columns]
    report(not missing, f"colonnes attendues présentes {'' if not missing else f'(manquantes : {missing})'}")
    return not missing


def check_runs_clean() -> None:
    print("\nMission 2 : data/exports/runs_clean_powerquery.csv (Power Query)")
    df = read_export("runs_clean_powerquery.csv")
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
    # The Power Query export predates the data fixes, so excluded ids are removed here.
    df = df[~df["activity_id"].astype("int64").isin(excluded_ids())]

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
    # expected.json is a frozen test on Strava efforts, so Garmin only runs are left out.
    df = df[~df["activity_id"].isin(garmin_only_ids())]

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
    got = dict(zip(df["target_m"].astype(float), df["time_s"].astype(float)))
    efforts = read_export("best_efforts.csv")
    if efforts is None:
        print(f"  {SKIP} best_efforts.csv absent, records non vérifiables")
        return
    efforts["target_m"] = efforts["target_m"].astype(float)
    # A record is the minimum of the best efforts for its distance.
    best_all = efforts.groupby("target_m")["time_s"].min()
    # expected.json stays a frozen test on the Strava efforts only.
    strava = efforts[~efforts["activity_id"].astype("int64").isin(garmin_only_ids())]
    best_strava = strava.groupby("target_m")["time_s"].min()
    for r in EXPECTED["personal_records"]:
        target = r["target_m"]
        ok = target in got and target in best_all and abs(got[target] - best_all[target]) <= 1
        report(ok, f"record {target / 1000:g} km = meilleur effort de la distance")
        ok = target in best_strava and abs(best_strava[target] - r["time_s"]) <= 1
        report(ok, f"record {target / 1000:g} km sur les efforts Strava")


# The Strava history is frozen, so its values never change.
STRAVA_RUNS = 127
STRAVA_KM = 1117.75
PAIRS = 41
GARMIN_ACTIVITIES = ROOT / "data" / "staging" / "garmin_activities.parquet"
NO_GEAR = "Non renseigné"


def check_merge() -> None:
    print("\nFusion Strava et Garmin : data/strava.duckdb")
    if not DB_PATH.exists():
        print(f"  {SKIP} base absente, lance make build puis sql/02")
        return
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        def one(sql: str):
            return con.execute(sql).fetchone()

        n_pairs, n_strava, n_garmin = one(
            "SELECT count(*), count(DISTINCT activity_id), count(DISTINCT garmin_activity_id) "
            "FROM runs_clean WHERE source = 'strava' AND garmin_activity_id IS NOT NULL"
        )
        report(n_pairs == n_strava == n_garmin == PAIRS, f"{PAIRS} paires Strava et Garmin, une pour une")

        n_strava_runs, strava_km = one("SELECT count(*), sum(distance_km) FROM runs_clean WHERE source = 'strava'")
        report(n_strava_runs == STRAVA_RUNS, f"{STRAVA_RUNS} courses Strava dans runs_clean")
        report(abs(strava_km - STRAVA_KM) <= 0.005, f"distance Strava {STRAVA_KM} km")

        # Garmin only runs = Garmin activities that are not paired with a Strava run.
        # Same filter as garmin_only in sql/02: 1 km or more. ingest.py already keeps running types only.
        n_activities, n_paired = one(
            f"SELECT count(*), count(*) FILTER (WHERE activityId IN (SELECT garmin_activity_id FROM garmin_pairs)) "
            f"FROM read_parquet('{GARMIN_ACTIVITIES}') WHERE distance >= 1000"
        )
        expected_garmin = n_activities - n_paired
        n_garmin_runs, garmin_km = one(
            "SELECT count(*), coalesce(sum(distance_km), 0) FROM runs_clean WHERE source = 'garmin'"
        )
        report(n_garmin_runs == expected_garmin,
               f"{expected_garmin} courses Garmin seules ({n_activities} activités Garmin de 1 km ou plus - {n_paired} paires)"
               + ("" if n_garmin_runs == expected_garmin else f", trouvé {n_garmin_runs}"))

        total_km = one("SELECT sum(distance_km) FROM runs_clean")[0]
        report(abs(total_km - (strava_km + garmin_km)) <= 0.01,
               f"distance totale {total_km:.2f} km = Strava {strava_km:.2f} + Garmin seules {garmin_km:.2f}")
        report(one("SELECT count(*) = count(DISTINCT activity_id) FROM runs_clean")[0], "activity_id unique")

        close = one(
            "SELECT count(*) FROM (SELECT epoch(CAST(start_time AS TIMESTAMP)) - "
            "lag(epoch(CAST(start_time AS TIMESTAMP))) OVER (ORDER BY start_time) AS gap FROM runs_clean) "
            "WHERE gap <= 60"
        )[0]
        report(close == 0, "aucune course en double (deux départs à 60 s ou moins)")

        # Missing gear is a warning only. It must not stop the nightly refresh.
        no_gear = con.execute(
            "SELECT activity_id, start_time FROM runs_clean "
            "WHERE source = 'garmin' AND gear = ? ORDER BY start_time", [NO_GEAR]
        ).fetchall()
        for activity_id, start_time in no_gear:
            warn(f"matériel '{NO_GEAR}' pour la course Garmin {activity_id} du {start_time[:10]} "
                 "(ajoute une ligne dans config/gear_overrides.csv)")

        no_track = {
            r[0]
            for r in con.execute(
                "SELECT activity_id FROM runs_clean "
                "WHERE activity_id NOT IN (SELECT activity_id FROM track_points)"
            ).fetchall()
        }
        report(not no_track, "chaque course a des points GPS" + ("" if not no_track else f" (sans points : {sorted(no_track)})"))

        kept = {r[0] for r in con.execute("SELECT activity_id FROM runs_clean").fetchall()} & excluded_ids()
        report(not kept, "aucune activité exclue dans runs_clean" + ("" if not kept else f" ({sorted(kept)})"))

        in_efforts = {r[0] for r in con.execute("SELECT DISTINCT activity_id FROM best_efforts").fetchall()} & excluded_ids()
        report(not in_efforts, "aucune activité exclue dans best_efforts" + ("" if not in_efforts else f" ({sorted(in_efforts)})"))

        export = read_export("runs_clean.csv")
        if export is None:
            report(False, "data/exports/runs_clean.csv absent (lance sql/02)")
        else:
            n_view = one("SELECT count(*) FROM runs_clean")[0]
            report(len(export) == n_view, f"runs_clean.csv a autant de lignes que la vue ({n_view})")
            labels = set(export["name"].dropna().unique())
            report(labels == {"Course à pied"}, "runs_clean.csv : seulement le libellé neutre dans name")

        device = one(
            "SELECT count(DISTINCT activity_id) FROM track_points "
            "WHERE source = 'strava' AND distance_source = 'device'"
        )[0]
        report(device == PAIRS, f"{PAIRS} courses Strava avec distance_source = 'device'")


def check_marathon_scenarios() -> None:
    print("\nMission 6 : data/exports/marathon_scenarios.csv (notebook)")
    df = read_export("marathon_scenarios.csv")
    if df is None:
        report(False, "data/exports/marathon_scenarios.csv absent (lance le notebook 02_modeling)")
        return
    runs_csv = EXPORTS / "runs_clean.csv"
    fresh = runs_csv.exists() and (EXPORTS / "marathon_scenarios.csv").stat().st_mtime > runs_csv.stat().st_mtime
    report(fresh, "marathon_scenarios.csv plus récent que runs_clean.csv (sinon relance le notebook)")
    if not require_columns(df, ["scénario", "marathon_s"]):
        return
    order = list(df["scénario"])
    report(order == ["optimiste", "réaliste", "prudent"], f"scénarios dans l'ordre optimiste, réaliste, prudent ({order})")
    times = df["marathon_s"].astype(float)
    report(times.is_monotonic_increasing and times.is_unique, "temps strictement croissants, l'optimiste est le plus rapide")
    # 2:30:00 to 6:00:00
    report(times.between(9000, 21600).all(), "chaque temps marathon entre 2:30:00 et 6:00:00")
    # Short labels for the dashboard
    if require_columns(df, ["hypothese_courte"]):
        lengths = df["hypothese_courte"].fillna("").str.len()
        report(lengths.between(1, 50).all(), f"hypothese_courte de 50 caractères ou moins (max {lengths.max()})")


def check_progression_forecasts() -> None:
    print("\nMission 6 : data/exports/progression_forecasts.csv (notebook)")
    df = read_export("progression_forecasts.csv")
    if df is None:
        report(False, "data/exports/progression_forecasts.csv absent (lance le notebook 02_modeling)")
        return
    runs_csv = EXPORTS / "runs_clean.csv"
    fresh = runs_csv.exists() and (EXPORTS / "progression_forecasts.csv").stat().st_mtime > runs_csv.stat().st_mtime
    report(fresh, "progression_forecasts.csv plus récent que runs_clean.csv (sinon relance le notebook)")
    if not require_columns(df, ["distance_m", "month", "kind", "time_s", "low_s", "high_s", "validated"]):
        return
    report({5000.0, 10000.0, 21097.5} <= set(df["distance_m"].astype(float)), "les 3 distances présentes (5 km, 10 km, semi)")
    validated = df["validated"].astype(str).str.lower() == "true"
    forecast = df[df["kind"] == "forecast"]
    ok_forecast = forecast[validated[forecast.index]]
    actual = df[df["kind"] == "actual"]
    never_up = True
    for distance, g in ok_forecast.groupby("distance_m"):
        g = g.sort_values("month")
        last_record = actual[actual["distance_m"] == distance].sort_values("month")["time_s"].iloc[-1]
        never_up &= g["time_s"].is_monotonic_decreasing and g["time_s"].iloc[0] <= last_record
    report(bool(never_up), "projections jamais en hausse, et la première au plus égale au dernier record")
    inside = ((forecast["low_s"] <= forecast["time_s"]) & (forecast["time_s"] <= forecast["high_s"])).all()
    report(bool(inside), "low_s <= time_s <= high_s sur chaque projection")
    report(not (~validated[forecast.index]).any(), "aucune projection pour une distance non validée")


# Target distances of sql/03, in meters.
DISTANCES = [1000.0, 5000.0, 10000.0, 15000.0, 21097.5, 30000.0]


def check_pr_progression_reliable() -> None:
    print("\nDashboard : data/exports/pr_progression_reliable.csv (SQL)")
    df = read_export("pr_progression_reliable.csv")
    efforts = read_export("best_efforts.csv")
    if df is None or efforts is None:
        report(False, "pr_progression_reliable.csv ou best_efforts.csv absent (lance sql/04)")
        return
    if not require_columns(df, ["target_m", "start_time", "time_s", "distance_source"]):
        return
    df["target_m"] = df["target_m"].astype(float)
    report(not (df["distance_source"] == "haversine").any(), "aucun effort haversine")
    efforts["target_m"] = efforts["target_m"].astype(float)
    best = efforts[efforts["distance_source"] != "haversine"].groupby("target_m")["time_s"].min()
    decreasing = True
    last_is_best = True
    for target, g in df.groupby("target_m"):
        times = g.sort_values("start_time")["time_s"]
        decreasing &= bool((times.diff().dropna() < 0).all())
        last_is_best &= target in best and times.iloc[-1] == best[target]
    report(decreasing, "time_s strictement décroissant dans le temps pour chaque distance")
    report(last_is_best, "dernier record = meilleur effort fiable de best_efforts pour chaque distance")
    missing = [d for d in DISTANCES if d not in set(df["target_m"])]
    report(not missing, "au moins une ligne par distance" + ("" if not missing else f" (manquantes : {missing})"))


def main() -> int:
    print("Correction automatique des missions")
    for check in (check_runs_clean, check_best_efforts, check_personal_records, check_merge,
                  check_pr_progression_reliable, check_marathon_scenarios, check_progression_forecasts):
        try:
            check()
        except Exception as exc:  # noqa: BLE001
            # A badly formatted file should give a message, not a crash.
            report(False, f"fichier illisible ou colonne mal typée : {exc}")
    if not results:
        print("\nAucun livrable trouvé dans data/exports/. Commence par la mission 2.")
        return 0
    print(f"\nScore : {sum(results)}/{len(results)} contrôles réussis")
    print(f"Avertissements : {len(warnings)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
