-- =====================================================================
-- MISSION 4 : meilleurs efforts sur 1 / 5 / 10 / 15 / 21,0975 / 30 km
-- Outil : DuckDB.
-- =====================================================================
-- Définition (validée par make check, 15/15) :
--   Pour chaque point de départ A d'une course, on cherche le PREMIER
--   point B de la même course tel que B.distance_m >= A.distance_m + D.
--   Le temps de l'effort vaut B.elapsed_s - A.elapsed_s.
--   Le meilleur effort de la course est le plus petit de ces temps.
--
-- Prérequis : la table track_points (créée par make build).
-- Ce fichier peut être relancé en entier. Il recrée la table
-- target_distances et la vue best_efforts, puis refait l'export.
--
-- Résultats obtenus le 21/11/2026 :
--   310 meilleurs efforts (127 courses sur 1 km, 117 sur 5 km,
--   38 sur 10 km, 15 sur 15 km, 11 sur le semi, 2 sur 30 km).
--   Records : 1 km 213 s, 5 km 1169 s, 10 km 2489 s, 15 km 4267 s,
--   semi 6631 s, 30 km 11064 s.
-- =====================================================================


-- ---------------------------------------------------------------------
-- 1. Table des distances cibles (en mètres)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE target_distances AS
SELECT *
FROM (VALUES (1000.0), (5000.0), (10000.0), (15000.0), (21097.5), (30000.0)) AS t(target_m);


-- ---------------------------------------------------------------------
-- 2. Course test : 20449947050 (04/10/2026, 5059 m, 1195 points,
--    un point par seconde sans trou, source device).
--    Meilleur 1 km par self join.
--    Résultat : 213 s (départ au point 143 à 585,6 m,
--    arrivée au point 356 à 1586,1 m, le point 355 est à 1581,6 m).
-- ---------------------------------------------------------------------
WITH paires AS (
    SELECT
        a.point_idx        AS idx_a,
        a.elapsed_s        AS t_a,
        a.distance_m       AS d_a,
        min(b.elapsed_s)   AS t_b
    FROM track_points a
    JOIN track_points b
      ON b.activity_id = a.activity_id
     AND b.distance_m >= a.distance_m + 1000
    WHERE a.activity_id = 20449947050
    GROUP BY a.point_idx, a.elapsed_s, a.distance_m
)
SELECT
    idx_a,
    t_a,
    round(d_a, 1)   AS d_a,
    t_b,
    t_b - t_a       AS time_s
FROM paires
ORDER BY time_s
LIMIT 5;

-- Le self join fabrique 460 723 lignes intermédiaires
-- pour une seule course de 1195 points et une seule distance.
SELECT count(*) AS nb_lignes_intermediaires
FROM track_points a
JOIN track_points b
  ON b.activity_id = a.activity_id
 AND b.distance_m >= a.distance_m + 1000
WHERE a.activity_id = 20449947050;


-- ---------------------------------------------------------------------
-- 3. Même calcul avec un ASOF JOIN.
--    Pour chaque point A, DuckDB ne garde qu'un seul point B :
--    celui qui a la plus petite distance au-dessus de la cible.
--    Résultat : 213 s, avec 949 lignes au lieu de 460 723.
-- ---------------------------------------------------------------------
SELECT
    a.point_idx                  AS idx_a,
    a.elapsed_s                  AS t_a,
    round(a.distance_m, 1)       AS d_a,
    b.elapsed_s                  AS t_b,
    round(b.distance_m, 1)       AS d_b,
    b.elapsed_s - a.elapsed_s    AS time_s
FROM track_points a
ASOF JOIN track_points b
  ON a.activity_id = b.activity_id
 AND b.distance_m >= a.distance_m + 1000
WHERE a.activity_id = 20449947050
ORDER BY time_s
LIMIT 5;

SELECT count(*) AS nb_lignes_asof
FROM track_points a
ASOF JOIN track_points b
  ON a.activity_id = b.activity_id
 AND b.distance_m >= a.distance_m + 1000
WHERE a.activity_id = 20449947050;


-- ---------------------------------------------------------------------
-- 4. Comparaison des deux méthodes départ par départ.
--    Résultat : 949 départs, 0 écart, 213 s des deux côtés.
-- ---------------------------------------------------------------------
WITH via_self AS (
    SELECT
        a.point_idx                      AS idx_a,
        min(b.elapsed_s) - a.elapsed_s   AS time_s
    FROM track_points a
    JOIN track_points b
      ON b.activity_id = a.activity_id
     AND b.distance_m >= a.distance_m + 1000
    WHERE a.activity_id = 20449947050
    GROUP BY a.point_idx, a.elapsed_s
),
via_asof AS (
    SELECT
        a.point_idx                  AS idx_a,
        b.elapsed_s - a.elapsed_s    AS time_s
    FROM track_points a
    ASOF JOIN track_points b
      ON a.activity_id = b.activity_id
     AND b.distance_m >= a.distance_m + 1000
    WHERE a.activity_id = 20449947050
)
SELECT
    count(*)                                                    AS nb_departs,
    count(*) FILTER (WHERE s.time_s IS DISTINCT FROM f.time_s)  AS nb_ecarts,
    min(s.time_s)                                               AS best_self,
    min(f.time_s)                                               AS best_asof
FROM via_self s
FULL OUTER JOIN via_asof f
  ON s.idx_a = f.idx_a;


-- ---------------------------------------------------------------------
-- 5. Contrôle de couverture entre runs_clean et track_points.
--    17554771714 : trace de 316 m, absente de runs_clean (moins de 1 km).
--    16496860446 : course de 13,87 km sans trace GPS.
--    D'où 127 courses avec un effort de 1 km, et pas 128.
--    Nécessite la vue runs_clean (sql/02_clean_runs.sql).
-- ---------------------------------------------------------------------
WITH traces AS (
    SELECT
        activity_id,
        round(max(distance_m))   AS distance_trace_m,
        count(*)                 AS nb_points
    FROM track_points
    GROUP BY activity_id
)
SELECT
    r.activity_id        AS id_runs_clean,
    r.distance_km,
    t.activity_id        AS id_track_points,
    t.distance_trace_m,
    t.nb_points
FROM runs_clean r
FULL OUTER JOIN traces t
  ON r.activity_id = t.activity_id
WHERE r.activity_id IS NULL
   OR t.activity_id IS NULL
   OR t.distance_trace_m < 1000;


-- ---------------------------------------------------------------------
-- 6. Vue best_efforts : toutes les courses et toutes les distances.
--    starts  : chaque point est recopié une fois par distance cible.
--    efforts : ASOF JOIN, un seul point B par départ et par distance.
--    best    : QUALIFY garde la ligne du meilleur effort.
--              En cas d'ex aequo, on garde le départ le plus tôt.
--    hr      : FC moyenne entre le départ et l'arrivée de l'effort.
--    sources : source de la distance de la course.
--    La date est calculée en UTC, comme dans tout le projet.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW best_efforts AS
WITH starts AS (
    SELECT
        p.activity_id,
        p.timestamp,
        p.elapsed_s,
        p.distance_m,
        t.target_m
    FROM track_points p
    CROSS JOIN target_distances t
),
efforts AS (
    SELECT
        a.activity_id,
        a.target_m,
        a.timestamp                  AS start_ts,
        a.elapsed_s                  AS t_a,
        b.elapsed_s                  AS t_b,
        b.elapsed_s - a.elapsed_s    AS time_s
    FROM starts a
    ASOF JOIN track_points b
      ON a.activity_id = b.activity_id
     AND b.distance_m >= a.distance_m + a.target_m
),
best AS (
    SELECT *
    FROM efforts
    QUALIFY row_number() OVER (
        PARTITION BY activity_id, target_m
        ORDER BY time_s, t_a
    ) = 1
),
hr AS (
    SELECT
        be.activity_id,
        be.target_m,
        round(avg(h.heart_rate)) AS avg_hr
    FROM best be
    JOIN track_points h
      ON h.activity_id = be.activity_id
     AND h.elapsed_s BETWEEN be.t_a AND be.t_b
    GROUP BY be.activity_id, be.target_m
),
sources AS (
    SELECT
        activity_id,
        any_value(distance_source) AS distance_source
    FROM track_points
    GROUP BY activity_id
)
SELECT
    be.activity_id,
    CAST(timezone('UTC', be.start_ts) AS DATE)       AS run_date,
    be.target_m,
    be.time_s,
    round(be.time_s / (be.target_m / 1000), 1)       AS pace_s_per_km,
    hr.avg_hr,
    s.distance_source
FROM best be
LEFT JOIN hr
  ON hr.activity_id = be.activity_id
 AND hr.target_m = be.target_m
LEFT JOIN sources s
  ON s.activity_id = be.activity_id;


-- ---------------------------------------------------------------------
-- 7. Contrôle de la vue : un record par distance.
--    Attendu : 310 lignes, temps 213 / 1169 / 2489 / 4267 / 6631 / 11064.
-- ---------------------------------------------------------------------
SELECT
    *,
    count(*) OVER () AS nb_lignes_vue
FROM best_efforts
QUALIFY row_number() OVER (PARTITION BY target_m ORDER BY time_s) = 1
ORDER BY target_m;


-- ---------------------------------------------------------------------
-- 8. Records longs selon la source de la distance.
--    Les traces haversine ont une distance recalculée un peu surestimée.
--    Le record du semi (6631 s) et celui du 30 km (11064 s) viennent
--    de la sortie du 30/11/2025 (haversine). Strava ne lui donne que
--    29,25 km, donc son 30 km n'en est pas vraiment un.
--    Sans haversine : semi 6691 s (15/05/2026), 30 km 11846 s (janvier 2026).
--    À prendre en compte pour la prévision marathon (mission 6).
-- ---------------------------------------------------------------------
SELECT
    target_m,
    distance_source,
    count(*)                      AS nb_courses,
    min(time_s)                   AS meilleur_s,
    arg_min(run_date, time_s)     AS date_record
FROM best_efforts
WHERE target_m >= 15000
GROUP BY target_m, distance_source
ORDER BY target_m, distance_source;


-- ---------------------------------------------------------------------
-- 9. Export du livrable, puis make check dans le Terminal.
-- ---------------------------------------------------------------------
COPY (
    SELECT activity_id, target_m, time_s
    FROM best_efforts
    ORDER BY activity_id, target_m
) TO 'data/exports/best_efforts.csv' (HEADER);
