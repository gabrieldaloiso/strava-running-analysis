-- =====================================================================
-- Core layer: runs and track points, Strava and Garmin merged.
-- One row of core.runs is one run, whatever the source.
-- For the 41 pairs, the Strava row and the Strava points are kept, like in v1.
-- Garmin fields (training effect, RPE, power, running dynamics) are joined
-- through garmin_activity_id, so the pairs get them too.
-- Heart rate interpolation, TRIMP, segments and daily load are added by
-- src/running/features/build.py. Efforts come from sql/21_efforts.sql.
-- =====================================================================


-- ---------------------------------------------------------------------
-- 1. Strava runs: filter, types and the v1 cleaning rules.
-- ---------------------------------------------------------------------
CREATE OR REPLACE TEMP VIEW strava_runs AS
SELECT
    activity_id,
    start_time,
    round(distance_m / 1000, 2)        AS distance_km,
    elapsed_time_s,
    moving_time_s,
    elevation_gain_m,
    avg_hr,
    max_hr,
    avg_cadence_one_foot * 2           AS avg_cadence_spm,
    gear
FROM staging.strava_activities
WHERE distance_m >= 1000
  AND activity_type = 'Course à pied'
  -- Known data fixes, versioned in config/excluded_activities.csv.
  AND activity_id NOT IN (SELECT activity_id FROM staging.excluded_activities);


-- ---------------------------------------------------------------------
-- 2. Strava and Garmin pairs.
-- Strava start_time is UTC. It matches Garmin startTimeGMT to the second.
-- A pair has a start gap of 60 s or less and a distance gap of 2 % or less.
-- Expected: 41 pairs, one to one (checked by make check).
-- ---------------------------------------------------------------------
CREATE TABLE core.garmin_pairs AS
SELECT
    s.activity_id                 AS strava_activity_id,
    CAST(g.activityId AS BIGINT)  AS garmin_activity_id,
    abs(epoch(CAST(s.start_time AS TIMESTAMP)) - epoch(CAST(g.startTimeGMT AS TIMESTAMP))) AS start_gap_s,
    abs(s.distance_km * 1000 - g.distance) / g.distance AS distance_gap
FROM strava_runs AS s
JOIN staging.garmin_activities AS g
  ON abs(epoch(CAST(s.start_time AS TIMESTAMP)) - epoch(CAST(g.startTimeGMT AS TIMESTAMP))) <= 60
 AND abs(s.distance_km * 1000 - g.distance) / g.distance <= 0.02;


-- ---------------------------------------------------------------------
-- 3. core.runs
-- Garmin only runs map the Garmin fields to the v1 columns (mapping validated on the 41 pairs).
-- A Garmin only run without a gear override gets 'Non renseigné'. make check warns about it.
-- local_date is the calendar day in Europe/Paris.
-- ---------------------------------------------------------------------
CREATE TABLE core.runs AS
WITH strava AS (
    SELECT
        s.activity_id                         AS run_id,
        'strava'                              AS source,
        s.activity_id                         AS strava_activity_id,
        p.garmin_activity_id,
        CAST(s.start_time AS TIMESTAMP)       AS start_time,
        s.distance_km,
        s.elapsed_time_s,
        s.moving_time_s,
        s.elevation_gain_m,
        s.avg_hr,
        s.max_hr,
        s.avg_cadence_spm,
        s.gear
    FROM strava_runs AS s
    LEFT JOIN core.garmin_pairs AS p
      ON p.strava_activity_id = s.activity_id
),
garmin_only AS (
    SELECT
        CAST(g.activityId AS BIGINT)                   AS run_id,
        'garmin'                                       AS source,
        CAST(NULL AS BIGINT)                           AS strava_activity_id,
        CAST(g.activityId AS BIGINT)                   AS garmin_activity_id,
        CAST(g.startTimeGMT AS TIMESTAMP)              AS start_time,
        round(g.distance / 1000, 2)                    AS distance_km,
        CAST(round(g.elapsedDuration) AS INTEGER)      AS elapsed_time_s,
        -- Rounded like the Strava values: whole seconds and 1 decimal for cadence.
        round(CAST(g.movingDuration AS DOUBLE))        AS moving_time_s,
        CAST(g.elevationGain AS DOUBLE)                AS elevation_gain_m,
        CAST(g.averageHR AS DOUBLE)                    AS avg_hr,
        CAST(g.maxHR AS DOUBLE)                        AS max_hr,
        round(CAST(g.averageRunningCadenceInStepsPerMinute AS DOUBLE), 1) AS avg_cadence_spm,
        coalesce(o.gear, 'Non renseigné')              AS gear
    FROM staging.garmin_activities AS g
    LEFT JOIN staging.gear_overrides AS o
      ON o.garmin_activity_id = g.activityId
    WHERE g.distance >= 1000
      AND g.activityId NOT IN (SELECT garmin_activity_id FROM core.garmin_pairs)
),
merged AS (
    SELECT * FROM strava
    UNION ALL
    SELECT * FROM garmin_only
),
distance_sources AS (
    SELECT activity_id, any_value(distance_source) AS distance_source
    FROM staging.strava_track_points
    GROUP BY activity_id
)
SELECT
    m.run_id,
    m.source,
    m.strava_activity_id,
    m.garmin_activity_id,
    m.start_time,
    CAST(timezone('Europe/Paris', timezone('UTC', m.start_time)) AS DATE) AS local_date,
    -- Phone app before the watch, then the Forerunner 165 (Strava file_id and Garmin FIT file_id).
    CASE WHEN m.garmin_activity_id IS NULL THEN 'phone' ELSE g.device END AS device,
    m.distance_km,
    m.elapsed_time_s,
    m.moving_time_s,
    CAST(round(m.moving_time_s / m.distance_km, 0) AS INTEGER) AS pace_s_per_km,
    m.elevation_gain_m,
    m.avg_hr,
    m.max_hr,
    m.avg_cadence_spm,
    m.gear,
    m.elapsed_time_s > 1.2 * m.moving_time_s       AS is_paused_a_lot,
    CASE WHEN m.source = 'garmin' THEN 'device' ELSE d.distance_source END AS distance_source,
    -- Air weather at the start hour (Open-Meteo archive).
    w.temperature_c,
    w.humidity_pct,
    w.wind_kmh,
    -- Garmin fields. NULL for phone runs.
    g.aerobicTrainingEffect                        AS aerobic_te,
    g.anaerobicTrainingEffect                      AS anaerobic_te,
    g.rpe,
    g.feel,
    g.vO2MaxValue                                  AS vo2max,
    g.avgPower                                     AS avg_power_w,
    g.normPower                                    AS norm_power_w,
    g.avgGroundContactTime                         AS avg_ground_contact_ms,
    g.avgStrideLength                              AS avg_stride_length_cm,
    g.avgVerticalOscillation                       AS avg_vertical_oscillation_cm,
    g.avgVerticalRatio                             AS avg_vertical_ratio,
    g.hrTimeInZone_1 AS garmin_hr_zone1_s, g.hrTimeInZone_2 AS garmin_hr_zone2_s,
    g.hrTimeInZone_3 AS garmin_hr_zone3_s, g.hrTimeInZone_4 AS garmin_hr_zone4_s,
    g.hrTimeInZone_5 AS garmin_hr_zone5_s,
    g.powerTimeInZone_1 AS power_zone1_s, g.powerTimeInZone_2 AS power_zone2_s,
    g.powerTimeInZone_3 AS power_zone3_s, g.powerTimeInZone_4 AS power_zone4_s,
    g.powerTimeInZone_5 AS power_zone5_s
FROM merged AS m
LEFT JOIN staging.garmin_activities AS g
  ON g.activityId = m.garmin_activity_id
LEFT JOIN distance_sources AS d
  ON d.activity_id = m.strava_activity_id
LEFT JOIN staging.weather AS w
  ON w.source = m.source
 AND w.activity_id = CASE WHEN m.source = 'strava' THEN m.strava_activity_id ELSE m.garmin_activity_id END;


-- ---------------------------------------------------------------------
-- 4. core.track_points
-- Strava points for the Strava runs (pairs included), Garmin points for the Garmin only runs.
-- Power and running dynamics come from the Garmin FIT file, joined on the timestamp.
-- No position column.
-- ---------------------------------------------------------------------
CREATE TABLE core.track_points AS
WITH points AS (
    SELECT
        r.run_id, t.point_idx, t.timestamp, t.elapsed_s, t.altitude_m, t.distance_m,
        t.heart_rate, CAST(t.cadence AS DOUBLE) AS cadence, t.speed_mps, t.distance_source,
        'strava' AS source, r.garmin_activity_id
    FROM staging.strava_track_points AS t
    JOIN core.runs AS r
      ON r.source = 'strava' AND r.strava_activity_id = t.activity_id
    UNION ALL
    SELECT
        r.run_id, t.point_idx, t.timestamp, t.elapsed_s, t.altitude_m, t.distance_m,
        t.heart_rate, t.cadence, t.speed_mps, t.distance_source,
        'garmin' AS source, r.garmin_activity_id
    FROM staging.garmin_track_points AS t
    JOIN core.runs AS r
      ON r.source = 'garmin' AND r.garmin_activity_id = t.activity_id
)
SELECT
    p.* EXCLUDE (garmin_activity_id),
    d.power_w,
    d.stance_time_ms,
    d.step_length_mm,
    d.vertical_oscillation_mm,
    d.vertical_ratio
FROM points AS p
LEFT JOIN staging.garmin_track_points AS d
  ON d.activity_id = p.garmin_activity_id
 AND d.timestamp = p.timestamp
ORDER BY p.run_id, p.point_idx;
