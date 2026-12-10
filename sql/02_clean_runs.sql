-- =====================================================================
-- Nettoyage des activités Strava, fusion avec Garmin et export de runs_clean
-- Contrôles : checks/check.py (make check).
-- À lancer depuis la racine du repo.
-- =====================================================================


-- ---------------------------------------------------------------------
-- 1. Table de correspondance des mois français
-- strptime() ne connaît pas 'janv.' ou 'févr.'.
-- On traduit donc l'abréviation Strava en numéro de mois sur 2 chiffres.
-- Attention : mars, mai, juin et août n'ont pas de point.
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE mois_fr AS
SELECT * FROM (VALUES
  ('janv.', '01'),
  ('févr.', '02'),
  ('mars',  '03'),
  ('avr.',  '04'),
  ('mai',   '05'),
  ('juin',  '06'),
  ('juil.', '07'),
  ('août',  '08'),
  ('sept.', '09'),
  ('oct.',  '10'),
  ('nov.',  '11'),
  ('déc.',  '12')
) AS t(mois, mois_num);


-- ---------------------------------------------------------------------
-- 1b. Excluded activities
-- Known data fixes, versioned in config/excluded_activities.csv.
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE excluded_activities AS
SELECT *
FROM read_csv('config/excluded_activities.csv', header = true,
              columns = {'activity_id': 'BIGINT', 'reason': 'VARCHAR'});


-- ---------------------------------------------------------------------
-- 2. Vue strava_runs
-- Étage 1 (base) : filtre, conversions de types et date en texte ISO.
-- Étage 2 : colonnes calculées à partir de distance_km.
-- La date brute a la forme '1 janv. 2026, 12:00:00'.
-- Le LEFT JOIN garde une course même si son mois est mal orthographié.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW strava_runs AS
WITH base AS (
    SELECT
        CAST("ID de l'activité" AS BIGINT) AS activity_id,
        replace(split_part("Date de l'activité", ' ', 3), ',', '')
            || '-' || mois_fr.mois_num
            || '-' || lpad(split_part("Date de l'activité", ' ', 1), 2, '0')
            || 'T' || split_part("Date de l'activité", ' ', 4) AS start_time,
        -- Neutral label. Original names stay in raw_activities only (privacy).
        'Course à pied' AS name,
        round(CAST("Distance_1" AS DOUBLE) / 1000, 2) AS distance_km,
        CAST("Temps écoulé" AS INTEGER) AS elapsed_time_s,
        CAST("Durée de déplacement" AS DOUBLE) AS moving_time_s,
        CAST("Dénivelé positif" AS DOUBLE) AS elevation_gain_m,
        CAST("Fréquence cardiaque moyenne" AS DOUBLE) AS avg_hr,
        CAST("Fréquence cardiaque max." AS DOUBLE) AS max_hr,
        CAST("Cadence moyenne" AS DOUBLE) * 2 AS avg_cadence_spm,
        "Matériel utilisé pour l'activité" AS gear
    FROM raw_activities
    LEFT JOIN mois_fr
        ON split_part("Date de l'activité", ' ', 2) = mois_fr.mois
    WHERE CAST("Distance_1" AS DOUBLE) >= 1000
      AND "Type d'activité" = 'Course à pied'
      -- Excluded activities never reach runs_clean.
      AND CAST("ID de l'activité" AS BIGINT) NOT IN (SELECT activity_id FROM excluded_activities)
)
SELECT
    activity_id,
    start_time,
    name,
    distance_km,
    elapsed_time_s,
    moving_time_s,
    CAST(round(moving_time_s / distance_km, 0) AS INTEGER) AS pace_s_per_km,
    elevation_gain_m,
    avg_hr,
    max_hr,
    avg_cadence_spm,
    gear,
    elapsed_time_s > 1.2 * moving_time_s AS is_paused_a_lot
FROM base
ORDER BY start_time DESC;


-- ---------------------------------------------------------------------
-- 2b. Strava and Garmin pairs
-- Strava start_time is UTC. It matches Garmin startTimeGMT to the second.
-- A pair has a start gap of 60 s or less and a distance gap of 2 % or less.
-- Expected: 41 pairs, one to one (checked by make check).
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE garmin_pairs AS
SELECT
    s.activity_id                 AS strava_activity_id,
    CAST(g.activityId AS BIGINT)  AS garmin_activity_id,
    abs(epoch(CAST(s.start_time AS TIMESTAMP)) - epoch(CAST(g.startTimeGMT AS TIMESTAMP))) AS start_gap_s,
    abs(s.distance_km * 1000 - g.distance) / g.distance AS distance_gap
FROM strava_runs AS s
JOIN raw_garmin_activities AS g
  ON abs(epoch(CAST(s.start_time AS TIMESTAMP)) - epoch(CAST(g.startTimeGMT AS TIMESTAMP))) <= 60
 AND abs(s.distance_km * 1000 - g.distance) / g.distance <= 0.02;

-- Gear of the Garmin only runs. The file is versioned in config/.
CREATE OR REPLACE TABLE gear_overrides AS
SELECT *
FROM read_csv('config/gear_overrides.csv', header = true,
              columns = {'garmin_activity_id': 'BIGINT', 'gear': 'VARCHAR'});


-- ---------------------------------------------------------------------
-- 2c. Vue runs_clean
-- Strava rows are kept as they are, also for the 41 pairs.
-- Garmin only runs map the Garmin activity fields to the same columns.
-- Their name is the same neutral label as the Strava rows, because Garmin names contain the town.
-- The 13 contract columns come first, then source and garmin_activity_id.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW runs_clean AS
WITH garmin_only AS (
    SELECT
        CAST(g.activityId AS BIGINT)                   AS activity_id,
        replace(g.startTimeGMT, ' ', 'T')              AS start_time,
        'Course à pied'                                AS name,
        round(g.distance / 1000, 2)                    AS distance_km,
        CAST(round(g.elapsedDuration) AS INTEGER)      AS elapsed_time_s,
        -- Rounded like the Strava values: whole seconds and 1 decimal for cadence.
        round(CAST(g.movingDuration AS DOUBLE))        AS moving_time_s,
        CAST(g.elevationGain AS DOUBLE)                AS elevation_gain_m,
        CAST(g.averageHR AS DOUBLE)                    AS avg_hr,
        CAST(g.maxHR AS DOUBLE)                        AS max_hr,
        round(CAST(g.averageRunningCadenceInStepsPerMinute AS DOUBLE), 1) AS avg_cadence_spm,
        -- A Garmin only run without an override is flagged, not dropped. make check warns about it.
        coalesce(o.gear, 'Non renseigné')              AS gear
    FROM raw_garmin_activities AS g
    LEFT JOIN gear_overrides AS o
      ON o.garmin_activity_id = g.activityId
    WHERE g.distance >= 1000
      AND g.activityId NOT IN (SELECT garmin_activity_id FROM garmin_pairs)
)
SELECT
    s.*,
    'strava'              AS source,
    p.garmin_activity_id
FROM strava_runs AS s
LEFT JOIN garmin_pairs AS p
  ON p.strava_activity_id = s.activity_id
UNION ALL
SELECT
    activity_id,
    start_time,
    name,
    distance_km,
    elapsed_time_s,
    moving_time_s,
    CAST(round(moving_time_s / distance_km, 0) AS INTEGER) AS pace_s_per_km,
    elevation_gain_m,
    avg_hr,
    max_hr,
    avg_cadence_spm,
    gear,
    elapsed_time_s > 1.2 * moving_time_s AS is_paused_a_lot,
    'garmin'              AS source,
    activity_id           AS garmin_activity_id
FROM garmin_only
ORDER BY start_time DESC;


-- ---------------------------------------------------------------------
-- 2d. Track points of the Garmin only runs
-- The Garmin rows are deleted first, so this file can be run again safely.
-- Garmin points have no lat and no lon on purpose.
-- ---------------------------------------------------------------------
DELETE FROM track_points WHERE source = 'garmin';

INSERT INTO track_points (
    activity_id, point_idx, timestamp, elapsed_s, lat, lon, altitude_m,
    distance_m, heart_rate, cadence, speed_mps, distance_source, source
)
SELECT
    activity_id, point_idx, timestamp, elapsed_s, NULL, NULL, altitude_m,
    distance_m, heart_rate, cadence, speed_mps, distance_source, 'garmin'
FROM raw_garmin_track_points
WHERE activity_id IN (SELECT activity_id FROM runs_clean WHERE source = 'garmin');


-- ---------------------------------------------------------------------
-- 2e. Export of the merged runs_clean view
-- Standard CSV like every pipeline export: comma, decimal point, UTF-8.
-- The notebook and Power BI read this file.
-- ---------------------------------------------------------------------
COPY (
    SELECT *
    FROM runs_clean
    ORDER BY start_time DESC
) TO 'data/exports/runs_clean.csv' (HEADER);
