-- =====================================================================
-- Marts of v1: the runs, efforts and records read by Power BI, Excel and make check.
-- Inputs: core.runs and core.efforts. Every view keeps its v1 columns.
-- All exports are standard CSV: comma, decimal point, UTF-8, start_time as ISO text in UTC.
-- Codes get a French label in their own column, for Tableau. Dates are ISO (YYYY-MM-DD).
-- =====================================================================

CREATE OR REPLACE MACRO marts.distance_label(m) AS
    CASE WHEN m = 21097.5 THEN 'semi' ELSE printf('%d km', CAST(m / 1000 AS INTEGER)) END;

-- Distance name on the dashboard.
CREATE OR REPLACE MACRO marts.distance_title(m) AS
    CASE m WHEN 21097.5 THEN 'Semi' WHEN 42195 THEN 'Marathon' ELSE marts.distance_label(m) END;

-- Short French month, for example 'janv. 2026'.
CREATE OR REPLACE MACRO marts.month_label(d) AS
    ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'][month(d)]
    || ' ' || year(d);

-- Seconds as m:ss, or h:mm:ss from one hour.
CREATE OR REPLACE MACRO marts.clock(x) AS
    CASE
        WHEN x IS NULL THEN NULL
        WHEN round(x) >= 3600 THEN printf('%d:%02d:%02d', CAST(round(x) AS BIGINT) // 3600,
                                          CAST(round(x) AS BIGINT) % 3600 // 60, CAST(round(x) AS BIGINT) % 60)
        ELSE printf('%d:%02d', CAST(round(x) AS BIGINT) // 60, CAST(round(x) AS BIGINT) % 60)
    END;

CREATE OR REPLACE MACRO marts.distance_source_label(s) AS
    CASE s WHEN 'device' THEN 'mesurée' WHEN 'device_interpolated' THEN 'interpolée' WHEN 'haversine' THEN 'recalculée par GPS' END;


-- ---------------------------------------------------------------------
-- 1. marts.runs_clean (contract in CLAUDE.md)
-- name is a neutral label. Activity names never reach the database.
-- garmin_activity_id is the Garmin id of the pair, or the run id for Garmin only runs.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW marts.runs_clean AS
SELECT
    run_id                                        AS activity_id,
    strftime(start_time, '%Y-%m-%dT%H:%M:%S')     AS start_time,
    'Course à pied'                               AS name,
    distance_km,
    elapsed_time_s,
    moving_time_s,
    pace_s_per_km,
    elevation_gain_m,
    avg_hr,
    max_hr,
    avg_cadence_spm,
    gear,
    is_paused_a_lot,
    source,
    garmin_activity_id
FROM core.runs;

-- One row per run with its local month, read by the monthly public tabs. Not exported.
CREATE OR REPLACE VIEW marts.run_months AS
SELECT CAST(date_trunc('month', local_date) AS DATE) AS month, start_time, device, distance_km, moving_time_s,
       pace_s_per_km, avg_hr, vo2max
FROM core.runs;

-- run_date is the local date (Europe/Paris), added at the end for Tableau.
COPY (
    SELECT c.*, r.local_date AS run_date
    FROM marts.runs_clean AS c
    JOIN core.runs AS r ON r.run_id = c.activity_id
    ORDER BY c.start_time DESC
) TO 'data/exports/runs_clean.csv' (HEADER);


-- ---------------------------------------------------------------------
-- 2. marts.best_efforts: the v1 columns of core.efforts.
-- distance_source is exported last. Models drop haversine efforts with it.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW marts.best_efforts AS
SELECT
    run_id AS activity_id,
    run_date,
    target_m,
    time_s,
    pace_s_per_km,
    avg_hr,
    distance_source
FROM core.efforts;

COPY (
    SELECT activity_id, run_date, target_m, marts.distance_label(target_m) AS distance_label, time_s,
           marts.distance_source_label(distance_source) AS distance_source_label, distance_source
    FROM marts.best_efforts
    ORDER BY activity_id, target_m
) TO 'data/exports/best_efforts.csv' (HEADER);




-- ---------------------------------------------------------------------
-- 3. Vue marts.personal_records
-- Pour chaque distance cible, le meilleur temps de tout l'historique.
-- row_number() numérote les efforts de chaque distance du plus rapide au plus lent.
-- En cas d'égalité, la course la plus ancienne passe devant.
-- QUALIFY garde le numéro 1 de chaque distance.
-- start_time vient de marts.runs_clean. C'est du texte au format ISO.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW marts.personal_records AS
SELECT
    b.target_m,
    b.time_s,
    r.start_time,
    b.activity_id,
    b.pace_s_per_km,
    b.distance_source
FROM marts.best_efforts AS b
JOIN marts.runs_clean AS r
    ON r.activity_id = b.activity_id
QUALIFY row_number() OVER (
    PARTITION BY b.target_m
    ORDER BY b.time_s, r.start_time
) = 1;


-- ---------------------------------------------------------------------
-- 4. Vue marts.pr_progression
-- Pour chaque distance cible, les courses où le record a été battu, dans l'ordre.
-- Le min en fenêtre regarde toutes les courses précédentes de la même distance.
-- Le cadre va de la première course (UNBOUNDED PRECEDING) à la course d'avant (1 PRECEDING).
-- La course actuelle est exclue. previous_record_s est donc le record avant cette course.
-- La CTE est nécessaire car WHERE s'exécute avant les fonctions de fenêtre.
-- La première course d'une distance compte comme premier record. Son gain reste NULL.
-- Une égalité avec l'ancien record ne compte pas comme un nouveau record.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW marts.pr_progression AS
WITH efforts AS (
    SELECT
        b.target_m,
        b.activity_id,
        r.start_time,
        b.time_s,
        b.distance_source,
        min(b.time_s) OVER (
            PARTITION BY b.target_m
            ORDER BY r.start_time
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS previous_record_s
    FROM marts.best_efforts AS b
    JOIN marts.runs_clean AS r
        ON r.activity_id = b.activity_id
)
SELECT
    target_m,
    start_time,
    activity_id,
    time_s,
    previous_record_s,
    previous_record_s - time_s AS gain_s,
    distance_source
FROM efforts
WHERE previous_record_s IS NULL
   OR time_s < previous_record_s;


-- ---------------------------------------------------------------------
-- 5. Vue marts.pr_progression_reliable
-- Same logic and columns as marts.pr_progression, used by the dashboard.
-- Haversine efforts are removed before the window, so they never count as a record.
-- previous_record_s and gain_s refer to the previous reliable record.
-- marts.pr_progression keeps every effort and is still exported and published.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW marts.pr_progression_reliable AS
WITH efforts AS (
    SELECT
        b.target_m,
        b.activity_id,
        r.start_time,
        b.time_s,
        b.distance_source,
        min(b.time_s) OVER (
            PARTITION BY b.target_m
            ORDER BY r.start_time
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS previous_record_s
    FROM marts.best_efforts AS b
    JOIN marts.runs_clean AS r
        ON r.activity_id = b.activity_id
    WHERE b.distance_source <> 'haversine'
)
SELECT
    target_m,
    start_time,
    activity_id,
    time_s,
    previous_record_s,
    previous_record_s - time_s AS gain_s,
    distance_source
FROM efforts
WHERE previous_record_s IS NULL
   OR time_s < previous_record_s;


-- ---------------------------------------------------------------------
-- 6. Vue marts.monthly_best
-- Meilleur temps par distance et par mois.
-- start_time est converti en TIMESTAMP puis ramené au premier jour du mois.
-- arg_min donne l'activité et la source de distance du meilleur temps du mois.
-- nb_efforts indique sur combien de courses le meilleur temps du mois est calculé.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW marts.monthly_best AS
SELECT
    b.target_m,
    CAST(date_trunc('month', CAST(r.start_time AS TIMESTAMP)) AS DATE) AS month,
    min(b.time_s) AS best_time_s,
    arg_min(b.activity_id, b.time_s) AS activity_id,
    arg_min(b.distance_source, b.time_s) AS distance_source,
    count(*) AS nb_efforts
FROM marts.best_efforts AS b
JOIN marts.runs_clean AS r
    ON r.activity_id = b.activity_id
GROUP BY b.target_m, month;


-- ---------------------------------------------------------------------
-- Exports
-- personal_records.csv est contrôlé par make check.
-- pr_progression.csv et pr_progression_reliable.csv alimentent la courbe en escalier de Power BI.
-- ---------------------------------------------------------------------
COPY (
    SELECT p.target_m, p.time_s, p.start_time, marts.distance_label(p.target_m) AS distance_label, r.local_date AS run_date
    FROM marts.personal_records AS p
    JOIN core.runs AS r ON r.run_id = p.activity_id
    ORDER BY p.target_m
) TO 'data/exports/personal_records.csv' (HEADER);

COPY (
    SELECT *, marts.distance_label(target_m) AS distance_label,
           marts.distance_source_label(distance_source) AS distance_source_label
    FROM marts.monthly_best
    ORDER BY target_m, month
) TO 'data/exports/monthly_best.csv' (HEADER);

COPY (
    SELECT p.*, marts.distance_label(p.target_m) AS distance_label,
           marts.distance_source_label(p.distance_source) AS distance_source_label, r.local_date AS run_date
    FROM marts.pr_progression AS p
    JOIN core.runs AS r ON r.run_id = p.activity_id
    ORDER BY p.target_m, p.start_time
) TO 'data/exports/pr_progression.csv' (HEADER);

-- Reliable progression for the dashboard step chart. No haversine effort.
COPY (
    SELECT p.*, marts.distance_label(p.target_m) AS distance_label,
           marts.distance_source_label(p.distance_source) AS distance_source_label, r.local_date AS run_date
    FROM marts.pr_progression_reliable AS p
    JOIN core.runs AS r ON r.run_id = p.activity_id
    ORDER BY p.target_m, p.start_time
) TO 'data/exports/pr_progression_reliable.csv' (HEADER);


-- ---------------------------------------------------------------------
-- marts.load_monthly: one row per month, for the Charge dashboard.
-- CTL and ATL come from core.daily_load. The current month is not complete.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW marts.load_monthly AS
WITH days AS (
    SELECT CAST(date_trunc('month', day) AS DATE) AS month, day, load, ctl, atl
    FROM core.daily_load
),
runs AS (
    SELECT CAST(date_trunc('month', local_date) AS DATE) AS month, count(*) AS n_runs, sum(distance_km) AS distance_km
    FROM core.runs
    GROUP BY 1
)
SELECT
    d.month,
    coalesce(any_value(r.n_runs), 0)              AS n_runs,
    round(coalesce(any_value(r.distance_km), 0), 1) AS distance_km,
    round(sum(d.load), 1)                         AS trimp,
    round(avg(d.ctl), 1)                          AS ctl_mean,
    round(avg(d.atl), 1)                          AS atl_mean,
    round(arg_max(d.ctl, d.day), 1)               AS ctl_end,
    round(arg_max(d.atl, d.day), 1)               AS atl_end,
    max(d.day) = last_day(d.month)                AS is_complete
FROM days AS d
LEFT JOIN runs AS r ON r.month = d.month
GROUP BY d.month
ORDER BY d.month;
