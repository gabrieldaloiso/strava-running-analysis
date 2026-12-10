-- =====================================================================
-- core.efforts: best effort of each run on 1 / 5 / 10 / 15 / 21.0975 / 30 km
-- =====================================================================
-- Definition (unchanged since v1):
--   For each start point A of a run, take the FIRST point B of the same run
--   with B.distance_m >= A.distance_m + D. The effort time is B.elapsed_s - A.elapsed_s.
--   The best effort of the run is the smallest of these times.
--   The ASOF JOIN gives the same result as a self join with far fewer rows.
--   On a tie, the earliest start wins.
-- Hard effort: within 5 % of the best time at that date on the same distance.
--   The best time at that date includes the effort itself.
--   Haversine efforts are never hard and never count as a best time,
--   because their distance is computed from positions and runs a bit long.
-- =====================================================================

CREATE OR REPLACE TEMP TABLE target_distances AS
SELECT * FROM (VALUES (1000.0), (5000.0), (10000.0), (15000.0), (21097.5), (30000.0)) AS t(target_m);

CREATE TABLE core.efforts AS
WITH starts AS (
    SELECT p.run_id, p.timestamp, p.elapsed_s, p.distance_m, t.target_m
    FROM core.track_points AS p
    CROSS JOIN target_distances AS t
),
efforts AS (
    SELECT
        a.run_id,
        a.target_m,
        a.timestamp                  AS start_ts,
        a.elapsed_s                  AS t_a,
        b.elapsed_s                  AS t_b,
        b.elapsed_s - a.elapsed_s    AS time_s
    FROM starts AS a
    ASOF JOIN core.track_points AS b
      ON a.run_id = b.run_id
     AND b.distance_m >= a.distance_m + a.target_m
),
best AS (
    SELECT *
    FROM efforts
    QUALIFY row_number() OVER (PARTITION BY run_id, target_m ORDER BY time_s, t_a) = 1
),
hr AS (
    SELECT be.run_id, be.target_m, round(avg(h.heart_rate)) AS avg_hr
    FROM best AS be
    JOIN core.track_points AS h
      ON h.run_id = be.run_id
     AND h.elapsed_s BETWEEN be.t_a AND be.t_b
    GROUP BY be.run_id, be.target_m
),
dated AS (
    SELECT
        be.run_id,
        r.start_time,
        r.local_date,
        -- UTC date of the effort start, like v1.
        CAST(timezone('UTC', be.start_ts) AS DATE)   AS run_date,
        be.target_m,
        be.time_s,
        be.t_a                                       AS start_elapsed_s,
        round(be.time_s / (be.target_m / 1000), 1)   AS pace_s_per_km,
        hr.avg_hr,
        r.distance_source,
        r.device
    FROM best AS be
    JOIN core.runs AS r
      ON r.run_id = be.run_id
    LEFT JOIN hr
      ON hr.run_id = be.run_id
     AND hr.target_m = be.target_m
),
to_date AS (
    SELECT
        *,
        CASE WHEN distance_source <> 'haversine' THEN
            min(CASE WHEN distance_source <> 'haversine' THEN time_s END) OVER (
                PARTITION BY target_m ORDER BY start_time ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            )
        END AS best_to_date_s
    FROM dated
)
SELECT
    *,
    coalesce(time_s <= 1.05 * best_to_date_s, false) AS is_hard
FROM to_date
ORDER BY run_id, target_m;
