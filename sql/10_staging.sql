-- =====================================================================
-- Staging layer: one table per source, typed, whitelisted columns only.
-- Inputs: data/raw/strava_export/activities.csv, the parquet files of
-- data/staging/ (written by src/running/ingest/) and config/.
-- No position, no activity name, no description, no profile field.
-- The three schemas are rebuilt from scratch on each run.
-- =====================================================================

DROP SCHEMA IF EXISTS marts CASCADE;
DROP SCHEMA IF EXISTS core CASCADE;
DROP SCHEMA IF EXISTS staging CASCADE;
CREATE SCHEMA staging;
CREATE SCHEMA core;
CREATE SCHEMA marts;


-- ---------------------------------------------------------------------
-- French month abbreviations of the Strava dates.
-- strptime() does not know 'janv.' or 'févr.'. mars, mai, juin and août have no dot.
-- ---------------------------------------------------------------------
CREATE TABLE staging.mois_fr AS
SELECT * FROM (VALUES
  ('janv.', '01'), ('févr.', '02'), ('mars', '03'), ('avr.', '04'),
  ('mai', '05'), ('juin', '06'), ('juil.', '07'), ('août', '08'),
  ('sept.', '09'), ('oct.', '10'), ('nov.', '11'), ('déc.', '12')
) AS t(mois, mois_num);


-- ---------------------------------------------------------------------
-- Strava activities. Names and descriptions are never read.
-- The raw date looks like '1 janv. 2026, 12:00:00' and is UTC.
-- Duplicate CSV headers get a suffix: Distance_1 is the distance in meters.
-- ---------------------------------------------------------------------
CREATE TABLE staging.strava_activities AS
WITH raw AS (
    SELECT *
    FROM read_csv('data/raw/strava_export/activities.csv', all_varchar = true, header = true)
)
SELECT
    CAST("ID de l'activité" AS BIGINT)                AS activity_id,
    "Type d'activité"                                 AS activity_type,
    replace(split_part("Date de l'activité", ' ', 3), ',', '')
        || '-' || m.mois_num
        || '-' || lpad(split_part("Date de l'activité", ' ', 1), 2, '0')
        || 'T' || split_part("Date de l'activité", ' ', 4) AS start_time,
    CAST("Distance_1" AS DOUBLE)                      AS distance_m,
    CAST("Temps écoulé" AS INTEGER)                   AS elapsed_time_s,
    CAST("Durée de déplacement" AS DOUBLE)            AS moving_time_s,
    CAST("Dénivelé positif" AS DOUBLE)                AS elevation_gain_m,
    CAST("Fréquence cardiaque moyenne" AS DOUBLE)     AS avg_hr,
    CAST("Fréquence cardiaque max." AS DOUBLE)        AS max_hr,
    -- Strava counts one foot. The x 2 happens in core.
    CAST("Cadence moyenne" AS DOUBLE)                 AS avg_cadence_one_foot,
    "Matériel utilisé pour l'activité"                AS gear,
    TRY_CAST("Calories" AS DOUBLE)                    AS calories,
    TRY_CAST("Effort relatif" AS DOUBLE)              AS relative_effort
FROM raw
LEFT JOIN staging.mois_fr AS m
    ON split_part("Date de l'activité", ' ', 2) = m.mois;


-- ---------------------------------------------------------------------
-- Parquet files written by the ingest modules.
-- ---------------------------------------------------------------------
CREATE TABLE staging.strava_track_points AS SELECT * FROM read_parquet('data/staging/strava_track_points.parquet');
CREATE TABLE staging.garmin_activities   AS SELECT * FROM read_parquet('data/staging/garmin_activities.parquet');
CREATE TABLE staging.garmin_track_points AS SELECT * FROM read_parquet('data/staging/garmin_track_points.parquet');
CREATE TABLE staging.garmin_laps         AS SELECT * FROM read_parquet('data/staging/garmin_laps.parquet');
CREATE TABLE staging.garmin_splits       AS SELECT * FROM read_parquet('data/staging/garmin_splits.parquet');
CREATE TABLE staging.garmin_hr_zones     AS SELECT * FROM read_parquet('data/staging/garmin_hr_zones.parquet');
CREATE TABLE staging.weather             AS SELECT * FROM read_parquet('data/staging/weather.parquet');


-- ---------------------------------------------------------------------
-- Versioned config files.
-- ---------------------------------------------------------------------
CREATE TABLE staging.excluded_activities AS
SELECT * FROM read_csv('config/excluded_activities.csv', header = true,
                       columns = {'activity_id': 'BIGINT', 'reason': 'VARCHAR'});

CREATE TABLE staging.gear_overrides AS
SELECT * FROM read_csv('config/gear_overrides.csv', header = true,
                       columns = {'garmin_activity_id': 'BIGINT', 'gear': 'VARCHAR'});
