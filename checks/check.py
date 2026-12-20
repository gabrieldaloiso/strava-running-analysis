"""Data checks on data/strava.duckdb and the CSV exports in data/exports/.

Run it with: make check
expected.json holds frozen values of the Strava history. They never change,
so any gap means a regression in the pipeline.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow.parquet as pq

from running import athlete, forecast_log, publish

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "data" / "exports"
DB_PATH = ROOT / "data" / "strava.duckdb"
EXCLUDED = ROOT / "config" / "excluded_activities.csv"
EXPECTED = json.loads((ROOT / "checks" / "expected.json").read_text())

# Days without a new run before make check prints a warning.
FRESH_DAYS = 3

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
    """Read a CSV whatever the separator and the decimal mark."""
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
        rows = con.execute("SELECT activity_id FROM marts.runs_clean WHERE source = 'garmin'").fetchall()
    return {r[0] for r in rows}


def require_columns(df: pd.DataFrame, columns: list[str]) -> bool:
    missing = [c for c in columns if c not in df.columns]
    report(not missing, f"colonnes attendues présentes {'' if not missing else f'(manquantes : {missing})'}")
    return not missing


def check_runs_clean() -> None:
    print("\nNettoyage : data/exports/runs_clean.csv (courses Strava)")
    df = read_export("runs_clean.csv")
    if df is None:
        print(f"  {SKIP} fichier absent (lance make refresh)")
        return
    exp = EXPECTED["runs_clean"]
    cols = [
        "activity_id", "start_time", "name", "distance_km", "elapsed_time_s",
        "moving_time_s", "pace_s_per_km", "elevation_gain_m", "avg_hr", "max_hr",
        "avg_cadence_spm", "gear", "is_paused_a_lot", "source",
    ]  # fmt: skip
    if not require_columns(df, cols):
        return
    # expected.json is a frozen test on the Strava history, so Garmin only runs are left out.
    df = df[df["source"] == "strava"]

    n, n_exp = len(df), exp["row_count"]
    report(n == n_exp, "nombre de lignes" + ("" if n == n_exp else f" ({n} au lieu de {n_exp})"))

    ids = set(df["activity_id"].astype("int64"))
    report(ids == set(exp["activity_ids"]), "les bons activity_id (ni doublon, ni oubli)")
    report(df["activity_id"].is_unique, "activity_id unique")

    report(abs(df["distance_km"].sum() - exp["total_distance_km"]) < 0.5, "distance_km correcte")
    report(abs(df["moving_time_s"].sum() - exp["total_moving_time_s"]) < 60, "moving_time_s correct")

    dates = pd.to_datetime(df["start_time"], errors="coerce")
    dates_ok = dates.notna().all() and dates.min().year == 2025 and dates.max().year == 2026
    report(dates_ok, "start_time au format ISO, de 2025 à 2026")

    pace = df["moving_time_s"] / df["distance_km"]
    pace_ok = (abs(df["pace_s_per_km"] - pace) <= 2).all()
    report(pace_ok, "pace_s_per_km cohérente avec temps et distance")

    cad = df["avg_cadence_spm"].dropna()
    # Strava counts one foot, so a value below 120 means the x 2 is missing.
    report(len(cad) > 0 and cad.between(120, 220).all(), "avg_cadence_spm en pas par minute")

    flag = df["is_paused_a_lot"].astype(str).str.lower().isin(["true", "1", "vrai"])
    flag_exp = df["elapsed_time_s"] > 1.2 * df["moving_time_s"]
    report((flag == flag_exp).all(), "is_paused_a_lot correct")


def check_best_efforts() -> None:
    print("\nMeilleurs efforts : data/exports/best_efforts.csv")
    df = read_export("best_efforts.csv")
    if df is None:
        print(f"  {SKIP} fichier absent (lance make refresh)")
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
    report(missing == 0, "aucun effort manquant" + ("" if missing == 0 else f" ({missing} manquants)"))
    report(extra == 0, "aucun effort en trop" + ("" if extra == 0 else f" ({extra} en trop)"))

    both = merged[merged["_merge"] == "both"]
    close = (abs(both["time_s"] - both["time_s_exp"]) <= 1).mean() if len(both) else 0
    report(close == 1, f"temps exacts à 1 s près : {close:.0%} des lignes")
    if close < 1 and len(both):
        worst = both.assign(gap=both["time_s"] - both["time_s_exp"]).groupby("target_m")["gap"].apply(lambda s: (s.abs() > 1).sum())
        for target, n in worst[worst > 0].items():
            print(f"     {target:>8.0f} m : {n} lignes fausses")


def check_personal_records() -> None:
    print("\nRecords personnels : data/exports/personal_records.csv")
    df = read_export("personal_records.csv")
    if df is None:
        print(f"  {SKIP} fichier absent (lance make refresh)")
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
            "FROM marts.runs_clean WHERE source = 'strava' AND garmin_activity_id IS NOT NULL"
        )
        report(n_pairs == n_strava == n_garmin == PAIRS, f"{PAIRS} paires Strava et Garmin, une pour une")

        n_strava_runs, strava_km = one("SELECT count(*), sum(distance_km) FROM marts.runs_clean WHERE source = 'strava'")
        report(n_strava_runs == STRAVA_RUNS, f"{STRAVA_RUNS} courses Strava dans runs_clean")
        report(abs(strava_km - STRAVA_KM) <= 0.005, f"distance Strava {STRAVA_KM} km")

        # Garmin only runs = Garmin activities that are not paired with a Strava run.
        # Same filter as garmin_only in sql/02: 1 km or more. ingest.py already keeps running types only.
        n_activities, n_paired = one(
            f"SELECT count(*), count(*) FILTER (WHERE activityId IN (SELECT garmin_activity_id FROM core.garmin_pairs)) "
            f"FROM read_parquet('{GARMIN_ACTIVITIES}') WHERE distance >= 1000"
        )
        expected_garmin = n_activities - n_paired
        n_garmin_runs, garmin_km = one(
            "SELECT count(*), coalesce(sum(distance_km), 0) FROM marts.runs_clean WHERE source = 'garmin'"
        )
        report(n_garmin_runs == expected_garmin,
               f"{expected_garmin} courses Garmin seules ({n_activities} activités Garmin de 1 km ou plus - {n_paired} paires)"
               + ("" if n_garmin_runs == expected_garmin else f", trouvé {n_garmin_runs}"))

        total_km = one("SELECT sum(distance_km) FROM marts.runs_clean")[0]
        report(abs(total_km - (strava_km + garmin_km)) <= 0.01,
               f"distance totale {total_km:.2f} km = Strava {strava_km:.2f} + Garmin seules {garmin_km:.2f}")
        report(one("SELECT count(*) = count(DISTINCT activity_id) FROM marts.runs_clean")[0], "activity_id unique")

        close = one(
            "SELECT count(*) FROM (SELECT epoch(CAST(start_time AS TIMESTAMP)) - "
            "lag(epoch(CAST(start_time AS TIMESTAMP))) OVER (ORDER BY start_time) AS gap FROM marts.runs_clean) "
            "WHERE gap <= 60"
        )[0]
        report(close == 0, "aucune course en double (deux départs à 60 s ou moins)")

        # Missing gear is a warning only. It must not stop the nightly refresh.
        no_gear = con.execute(
            "SELECT activity_id, start_time FROM marts.runs_clean "
            "WHERE source = 'garmin' AND gear = ? ORDER BY start_time", [NO_GEAR]
        ).fetchall()
        for activity_id, start_time in no_gear:
            warn(f"matériel '{NO_GEAR}' pour la course Garmin {activity_id} du {start_time[:10]} "
                 "(ajoute une ligne dans config/gear_overrides.csv)")

        no_track = {
            r[0]
            for r in con.execute(
                "SELECT activity_id FROM marts.runs_clean "
                "WHERE activity_id NOT IN (SELECT run_id FROM core.track_points)"
            ).fetchall()
        }
        report(not no_track, "chaque course a des points GPS" + ("" if not no_track else f" (sans points : {sorted(no_track)})"))

        kept = {r[0] for r in con.execute("SELECT activity_id FROM marts.runs_clean").fetchall()} & excluded_ids()
        report(not kept, "aucune activité exclue dans runs_clean" + ("" if not kept else f" ({sorted(kept)})"))

        in_efforts = {r[0] for r in con.execute("SELECT DISTINCT activity_id FROM marts.best_efforts").fetchall()} & excluded_ids()
        report(not in_efforts, "aucune activité exclue dans best_efforts" + ("" if not in_efforts else f" ({sorted(in_efforts)})"))

        export = read_export("runs_clean.csv")
        if export is None:
            report(False, "data/exports/runs_clean.csv absent (lance sql/02)")
        else:
            n_view = one("SELECT count(*) FROM marts.runs_clean")[0]
            report(len(export) == n_view, f"runs_clean.csv a autant de lignes que la vue ({n_view})")
            labels = set(export["name"].dropna().unique())
            report(labels == {"Course à pied"}, "runs_clean.csv : seulement le libellé neutre dans name")

        device = one(
            "SELECT count(DISTINCT run_id) FROM core.track_points "
            "WHERE source = 'strava' AND distance_source = 'device'"
        )[0]
        report(device == PAIRS, f"{PAIRS} courses Strava avec distance_source = 'device'")


def check_marathon_scenarios() -> None:
    print("\nScénarios marathon : data/exports/marathon_scenarios.csv")
    df = read_export("marathon_scenarios.csv")
    if df is None:
        report(False, "data/exports/marathon_scenarios.csv absent (lance make build)")
        return
    runs_csv = EXPORTS / "runs_clean.csv"
    fresh = runs_csv.exists() and (EXPORTS / "marathon_scenarios.csv").stat().st_mtime > runs_csv.stat().st_mtime
    report(fresh, "marathon_scenarios.csv plus récent que runs_clean.csv (sinon lance make build)")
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
    report(list(df.get("scenario_order", [])) == [1, 2, 3], "scenario_order 1, 2, 3")
    monthly = pd.read_csv(publish.PUBLIC / "marathon_scenarios_monthly.csv")
    current = monthly[monthly["month"] == monthly["month"].max()]
    same = (list(current["scenario"]) == order and list(current["marathon_s"]) == list(df["marathon_s"])
            and list(current["riegel_perso_s"]) == list(df["riegel_perso_s"]))  # fmt: skip
    report(same and current["month"].iloc[0] == f"{date.today():%Y-%m}-01",
           "marathon_scenarios_monthly : le mois en cours est égal à marathon_scenarios.csv")


def check_performance_forecasts() -> None:
    print("\nPrévisions : data/exports/performance_forecasts.csv")
    df = read_export("performance_forecasts.csv")
    if df is None:
        report(False, "data/exports/performance_forecasts.csv absent (lance make build)")
        return
    if not require_columns(df, ["distance_m", "kind", "validated", "time_s", "margin_s", "low_s", "high_s"]):
        return
    report({5000.0, 10000.0, 21097.5} <= set(df["distance_m"].astype(float)), "les 3 distances présentes (5 km, 10 km, semi)")
    validated = df["validated"].astype(str).str.lower() == "true"
    report(not (~validated & (df["kind"] == "prévision")).any(), "aucune prévision pour une distance non validée")
    headline = df[df["kind"] == "dernier effort appuyé"]
    report(len(headline) == headline["distance_m"].nunique() == 3, "un dernier effort appuyé par distance (titre Power BI)")
    report((df["margin_s"] > 0).all() and (df["low_s"] < df["time_s"]).all() and (df["time_s"] < df["high_s"]).all(),
           "chaque temps a une marge d'erreur")


# Target distances of sql/03, in meters.
DISTANCES = [1000.0, 5000.0, 10000.0, 15000.0, 21097.5, 30000.0]


def check_pr_progression_reliable() -> None:
    print("\nProgression des records : data/exports/pr_progression_reliable.csv")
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


# Frozen: 1 km segments of the phone runs with heart rate on 80 % of their duration or more.
PHONE_USABLE = 537
WEATHER_LAG_DAYS = 7
# A column name that matches this pattern must never exist in staging, core or marts.
FORBIDDEN_COLUMN = re.compile(
    r"(^|_)(lat|lon|lng)($|_)|latitude|longitude|position|location|activityname|description"
    r"|userinfo|displayname|fullname|owner|bodybattery|weight|height|sleep|wake|gender",
    re.I,
)


def check_v2_layers() -> None:
    print("\nCouches v2 : schémas staging, core et marts")
    if not DB_PATH.exists():
        print(f"  {SKIP} base absente, lance make build")
        return
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        def one(sql: str):
            return con.execute(sql).fetchone()

        # Privacy: no position, name or profile column, in the database and in the staging files.
        columns = con.execute(
            "SELECT table_schema || '.' || table_name, column_name FROM information_schema.columns "
            "WHERE table_schema IN ('staging', 'core', 'marts')"
        ).fetchall()
        for path in sorted((ROOT / "data" / "staging").glob("*.parquet")):
            columns += [(path.name, c) for c in pq.read_schema(path).names]
        bad = sorted({f"{t}.{c}" for t, c in columns if FORBIDDEN_COLUMN.search(c)})
        report(not bad, "aucune colonne de position, de nom ou de profil" + ("" if not bad else f" ({bad})"))
        names = sorted({t for t, c in columns if c.lower() == "name"})
        report(names == ["marts.runs_clean"], "la colonne name n'existe que dans marts.runs_clean (libellé neutre)")

        # Volumes
        n_runs, n_unique = one("SELECT count(*), count(DISTINCT run_id) FROM core.runs")
        n_marts = one("SELECT count(*) FROM marts.runs_clean")[0]
        report(n_runs == n_unique == n_marts, f"core.runs : {n_runs} sorties, une ligne par sortie, comme marts.runs_clean")
        no_points = one("SELECT count(*) FROM core.runs WHERE run_id NOT IN (SELECT run_id FROM core.track_points)")[0]
        report(no_points == 0, "chaque sortie de core.runs a des points")
        impossible = one("SELECT count(*) FROM core.runs WHERE pace_s_per_km NOT BETWEEN 150 AND 900 OR avg_hr NOT BETWEEN 80 AND 220")[0]
        report(impossible == 0, "aucune allure ni aucun cardio moyen impossible")
        bad_segments = one(
            "WITH expected AS (SELECT run_id, floor(max(distance_m) / 1000) AS n FROM core.track_points GROUP BY run_id), "
            "got AS (SELECT run_id, count(*) AS n FROM core.segments_1km GROUP BY run_id) "
            "SELECT count(*) FROM expected e LEFT JOIN got g USING (run_id) WHERE coalesce(g.n, 0) <> e.n"
        )[0]
        report(bad_segments == 0, "core.segments_1km : un segment par kilomètre complet de chaque trace")
        dup = one("SELECT count(*) - count(DISTINCT (run_id, target_m)) FROM core.efforts")[0]
        report(dup == 0, "core.efforts : une ligne par sortie et par distance")

        # Hard efforts
        bad_hard = one(
            "SELECT count(*) FROM core.efforts WHERE (is_hard AND (distance_source = 'haversine' "
            "OR time_s > 1.05 * best_to_date_s)) OR best_to_date_s > time_s"
        )[0]
        report(bad_hard == 0, "efforts appuyés : à 5 % du record à date, jamais haversine")

        # Heart rate coverage
        usable_rule = one("SELECT count(*) FROM core.segments_1km WHERE hr_usable <> (hr_coverage >= 0.8)")[0]
        report(usable_rule == 0, "segments : hr_usable vaut hr_coverage >= 80 %")
        watch_bad = one("SELECT count(*) FROM core.runs WHERE device <> 'phone' AND hr_coverage < 0.8")[0]
        report(watch_bad == 0, "chaque sortie de la montre a un cardio sur 80 % de sa durée ou plus")
        phone_usable = one("SELECT count(*) FROM core.segments_1km WHERE device = 'phone' AND hr_usable")[0]
        report(phone_usable == PHONE_USABLE, f"{PHONE_USABLE} segments Strava (Apple Watch SE 3) avec cardio utilisable"
               + ("" if phone_usable == PHONE_USABLE else f" (trouvé {phone_usable})"))
        filled_gap = one(
            "SELECT count(*) FROM core.track_points WHERE heart_rate IS NOT NULL AND heart_rate_filled IS DISTINCT FROM heart_rate"
        )[0]
        report(filled_gap == 0, "le cardio interpolé garde chaque mesure d'origine")

        # Load
        bad_trimp, n_flagged_wrong, n_scaled, n_estimated = one(
            "SELECT count(*) FILTER (WHERE trimp IS NULL OR trimp < 0), "
            "count(*) FILTER (WHERE trimp_estimated <> (hr_coverage < 0.5) "
            "OR trimp_scaled <> (hr_coverage >= 0.5 AND hr_coverage < 1)), "
            "count(*) FILTER (WHERE trimp_scaled), count(*) FILTER (WHERE trimp_estimated) FROM core.runs"
        )
        report(bad_trimp == 0, "TRIMP présent et positif sur chaque sortie")
        report(n_flagged_wrong == 0, "TRIMP estimé sous 50 % de couverture, corrigé entre 50 et 100 %")
        days_flags = one("SELECT sum(n_scaled), sum(n_estimated) FROM core.daily_load")
        report(days_flags == (n_scaled, n_estimated),
               f"core.daily_load signale les {n_scaled} TRIMP corrigés et les {n_estimated} estimés")
        n_days, span, runs_sum, load_gap = one(
            "SELECT count(*), datediff('day', min(day), max(day)) + 1, sum(n_runs), "
            "abs(sum(load) - (SELECT sum(trimp) FROM core.runs)) FROM core.daily_load"
        )
        first_day = one("SELECT min(local_date) FROM core.runs")[0]
        last_day = one("SELECT max(day) FROM core.daily_load")[0]
        report(n_days == span and runs_sum == n_runs and load_gap < 1e-6,
               "core.daily_load : un jour par ligne sans trou, toutes les sorties et toute la charge")
        report(one("SELECT min(day) FROM core.daily_load")[0] == first_day and last_day >= date.today() - timedelta(days=1),
               "core.daily_load va de la première sortie à aujourd'hui")

        # A rest week is normal, so an old latest run is a warning and not a failure.
        last_run = one("SELECT max(local_date) FROM core.runs")[0]
        age = (date.today() - last_run).days
        if age > FRESH_DAYS:
            warn(f"dernière sortie il y a {age} jours ({last_run}) : repos, ou synchronisation en panne")

        # Weather
        missing = con.execute(
            "SELECT run_id, start_time, start_time < now() - INTERVAL (?) DAY AS old FROM core.runs "
            "WHERE temperature_c IS NULL OR humidity_pct IS NULL OR wind_kmh IS NULL",
            [WEATHER_LAG_DAYS],
        ).fetchall()
        old = [m for m in missing if m[2]]
        report(not old, f"météo présente sur chaque sortie de plus de {WEATHER_LAG_DAYS} jours"
               + ("" if not old else f" ({len(old)} sans météo)"))
        for run_id, start_time, is_old in missing:
            if not is_old:
                warn(f"météo pas encore dans les archives pour la sortie {run_id} du {start_time:%Y-%m-%d}")
        bad_weather = one(
            "SELECT count(*) FROM core.runs WHERE NOT (temperature_c BETWEEN -25 AND 45 "
            "AND humidity_pct BETWEEN 0 AND 100 AND wind_kmh BETWEEN 0 AND 150)"
        )[0]
        report(bad_weather == 0, "météo dans des bornes plausibles")


# Studies with results in marts.study_results.
STUDIES = {"1", "2", "2b", "3", "4", "5"}


def check_studies() -> None:
    print("\nÉtudes : marts.study_results")
    if not DB_PATH.exists():
        print(f"  {SKIP} base absente, lance make build")
        return
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        res = con.execute("SELECT * FROM marts.study_results").df()
        n_log = con.execute("SELECT count(*) FROM marts.forecast_log").fetchall()[0][0]
        index = con.execute("SELECT pace_s_per_km FROM marts.fitness_index WHERE pace_s_per_km IS NOT NULL").df()
    report(set(res["study"]) == STUDIES, f"résultats présents pour les études {sorted(STUDIES)}")
    report(not res.duplicated(["study", "item"]).any(), "une ligne par étude et par résultat")
    report(res["verdict"].notna().all(), "chaque résultat a un verdict")
    report(not (res["low"] > res["high"]).any(), "bornes des intervalles dans l'ordre")
    report(len(index) > 0 and index["pace_s_per_km"].between(180, 720).all(), "indice de forme entre 3:00 et 12:00 par km")
    # The log only grows. A changed, removed or missing past row is a failure.
    found = forecast_log.problem()
    report(found is None, "journal des prévisions : aucune ligne passée modifiée ou perdue" + (f" ({found})" if found else ""))
    found = forecast_log.committed_problem()
    report(found is None, "journal des prévisions : le dernier commit de docs/forecast_log.csv est intact"
           + (f" ({found})" if found else ""))  # fmt: skip
    log = forecast_log.read()
    report(n_log == len(log) > 0, f"marts.forecast_log : les {len(log)} lignes du journal")
    report(not log.duplicated(["logged_on", "distance_m", "horizon"]).any(), "journal : une prévision par jour, distance et horizon")


# The Tableau intensity sheet is built on this format, so it must not change.
INTENSITY_COLUMNS = [
    "month", "covered_h", "easy_pct", "moderate_pct", "hard_pct", "display_under_z1_pct",
    "display_z1_pct", "display_z2_pct", "display_z3_pct", "display_z4_pct", "display_z5_pct",
]  # fmt: skip


def check_dashboard() -> None:
    print("\nOnglets du tableau de bord : data/exports/public/")
    tabs = {name: pd.read_csv(publish.PUBLIC / f"{name}.csv") for name in publish.DASHBOARD_SQL}
    report(len(tabs["overview_kpis"]) == 1, "overview_kpis : une seule ligne")
    report(tabs["overview_kpis"].notna().all(axis=None), "overview_kpis : aucune valeur vide")

    this_month = pd.Timestamp(date.today()).to_period("M")
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        first_hr = con.execute("SELECT min(month) FROM marts.run_months WHERE avg_hr IS NOT NULL").fetchall()[0][0]
    first_hr = pd.Timestamp(first_hr).to_period("M")
    for name, df in tabs.items():
        if name.endswith("_monthly"):
            key = next((c for c in ("distance_label", "target") if c in df), None)
            groups = [g for _, g in df.groupby(key)] if key else [df]
            found = [pd.PeriodIndex(g["month"].unique(), freq="M") for g in groups]
            ok = all(list(m) == list(pd.period_range(m[0], this_month, freq="M")) for m in found)
            since = ""
            if name == "cardio_monthly":
                ok &= found[0][0] == first_hr
                since = " depuis le premier mois avec cardio"
            report(ok, f"{name} : aucun mois manquant{since}")
        # record_s of record_progression_monthly is the old name of time_s.
        missing = [c for c in df if c.endswith("_s") and (name, c) != ("record_progression_monthly", "record_s")
                   and not {f"{c[:-2]}_day", f"{c[:-2]}_label"} <= set(df)]  # fmt: skip
        report(not missing, f"{name} : chaque durée a ses trois formes" + (f" (manque {missing})" if missing else ""))

    intensity = pd.read_csv(publish.PUBLIC / "intensity_monthly.csv")
    report(list(intensity) == INTENSITY_COLUMNS, "intensity_monthly : colonnes lues par Tableau, dans l'ordre")
    shares = intensity[["easy_pct", "moderate_pct", "hard_pct"]].dropna().sum(axis=1)
    report(((shares - 100).abs() < 0.001).all(), "intensity_monthly : les parts d'un mois font 100 %")

    now = tabs["forecast_scenarios"].set_index("target")
    report((now["optimiste_s"] <= now["realiste_s"]).all() and (now["realiste_s"] <= now["prudent_s"]).all(),
           "forecast_scenarios : optimiste, réaliste puis prudent")
    monthly = tabs["forecast_scenarios_monthly"]
    latest = monthly["month"] == monthly["month"].max()
    report(monthly.loc[monthly["is_latest"], "month"].nunique() == 1 and (monthly["is_latest"] == latest).all(),
           "forecast_scenarios_monthly : is_latest vrai pour un seul mois, le plus récent")
    last = monthly[latest].pivot(index="target", columns="scenario", values="time_s")
    same = all((last[label].reindex(now.index) == now[f"{c}_s"]).all()
               for label, c in (("Prudent", "prudent"), ("Réaliste", "realiste"), ("Optimiste", "optimiste")))  # fmt: skip
    report(same, "forecast_scenarios : égal au mois en cours de forecast_scenarios_monthly")


def check_public() -> None:
    print("\nSous-ensemble public : data/exports/public/")
    folder = publish.PUBLIC
    found = sorted(p.name for p in folder.glob("*.csv")) if folder.exists() else []
    report(found == sorted(publish.PUBLIC_FILES), f"exactement les {len(publish.PUBLIC_FILES)} fichiers prévus"
           + ("" if found == sorted(publish.PUBLIC_FILES) else f" (trouvé {found})"))  # fmt: skip
    body = athlete.load()
    for name in found:
        problems = publish.public_problems(name, (folder / name).read_text(encoding="utf-8"), body)
        report(not problems, f"public/{name} : aucune sortie, aucun jour, aucune limite de cardio"
               + (f" (trouvé : {', '.join(problems)})" if problems else ""))  # fmt: skip


def main() -> int:
    print("Contrôles des données et des exports")
    for check in (check_runs_clean, check_best_efforts, check_personal_records, check_merge,
                  check_pr_progression_reliable, check_v2_layers,
                  check_marathon_scenarios, check_performance_forecasts, check_studies, check_dashboard, check_public):
        try:
            check()
        except Exception as exc:  # noqa: BLE001
            # A badly formatted file should give a message, not a crash.
            report(False, f"fichier illisible ou colonne mal typée : {exc}")
    if not results:
        print("\nAucun export trouvé dans data/exports/. Lance make refresh.")
        return 0
    print(f"\nScore : {sum(results)}/{len(results)} contrôles réussis")
    print(f"Avertissements : {len(warnings)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
