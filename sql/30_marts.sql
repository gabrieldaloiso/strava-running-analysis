-- =====================================================================
-- Marts of v1: the runs, efforts and records read by Power BI, Excel and make check.
-- Inputs: core.runs and core.efforts. Every view keeps its v1 columns.
-- All exports are standard CSV: comma, decimal point, UTF-8, start_time as ISO text in UTC.
-- =====================================================================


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

COPY (
    SELECT * FROM marts.runs_clean ORDER BY start_time DESC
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
    SELECT activity_id, target_m, time_s, distance_source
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
-- Meilleur temps par distance et par mois. Lu par le notebook de modélisation.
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
-- monthly_best.csv est lu par le notebook de modélisation.
-- pr_progression.csv et pr_progression_reliable.csv alimentent la courbe en escalier de Power BI.
-- ---------------------------------------------------------------------
COPY (
    SELECT target_m, time_s, start_time
    FROM marts.personal_records
    ORDER BY target_m
) TO 'data/exports/personal_records.csv' (HEADER);

COPY (
    SELECT *
    FROM marts.monthly_best
    ORDER BY target_m, month
) TO 'data/exports/monthly_best.csv' (HEADER);

COPY (
    SELECT *
    FROM marts.pr_progression
    ORDER BY target_m, start_time
) TO 'data/exports/pr_progression.csv' (HEADER);

-- Reliable progression for the dashboard step chart. No haversine effort.
COPY (
    SELECT *
    FROM marts.pr_progression_reliable
    ORDER BY target_m, start_time
) TO 'data/exports/pr_progression_reliable.csv' (HEADER);
