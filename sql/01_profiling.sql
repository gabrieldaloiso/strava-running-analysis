-- =====================================================================
-- Profilage de l'export Strava brut
-- Tables : raw_activities (CSV brut, tout en texte), track_points.
-- Les requêtes se limitent aux points Strava (source = 'strava').
-- Détail des colonnes : docs/data_dictionary.md
-- Les résultats en commentaire portent sur l'export figé d'octobre 2026.
-- Ce fichier ne fait pas partie du pipeline. Il se lance à la main (make sql).
-- =====================================================================

-- Session views only. The raw CSV is never stored in the database.
CREATE OR REPLACE TEMP VIEW raw_activities AS
SELECT * FROM read_csv('data/raw/strava_export/activities.csv', all_varchar = true, header = true);
CREATE OR REPLACE TEMP VIEW track_points AS
SELECT *, 'strava' AS source FROM staging.strava_track_points;


-- ---------------------------------------------------------------------
-- 1. Activités par type
-- Résultat : 129 courses à pied, 3 marches, 1 vélo.
-- Seules les courses à pied passent dans runs_clean.
-- ---------------------------------------------------------------------
SELECT "Type d'activité", count(*) AS nb_activites
FROM raw_activities
GROUP BY "Type d'activité"
ORDER BY nb_activites DESC;


-- ---------------------------------------------------------------------
-- 2. Période couverte par les traces
-- Résultat : de septembre 2025 à octobre 2026, 128 traces.
-- ---------------------------------------------------------------------
SELECT
    min(timestamp)               AS premier_point,
    max(timestamp)               AS dernier_point,
    count(DISTINCT activity_id)  AS nb_traces
FROM track_points
WHERE source = 'strava';


-- ---------------------------------------------------------------------
-- 3. Valeurs vides sur les courses
-- Résultat : 129 courses, FC moyenne vide sur 12, cadence vide sur 88,
-- matériel vide sur 57. Le matériel vide est traité par la règle de gear.
-- ---------------------------------------------------------------------
SELECT
    count(*)                                               AS nb_courses,
    count(*) - count("Fréquence cardiaque moyenne")        AS sans_fc,
    count(*) - count("Cadence moyenne")                    AS sans_cadence,
    count(*) - count("Matériel utilisé pour l'activité")   AS sans_materiel
FROM raw_activities
WHERE "Type d'activité" = 'Course à pied';


-- ---------------------------------------------------------------------
-- 4. Points GPS par trace
-- Résultat : 128 traces, 2708 points en moyenne, de 77 à 11520.
-- ---------------------------------------------------------------------
WITH points_par_course AS (
    SELECT activity_id, count(*) AS nb_points
    FROM track_points
    WHERE source = 'strava'
    GROUP BY activity_id
)
SELECT
    round(avg(nb_points)) AS moy_points,
    min(nb_points)        AS min_points,
    max(nb_points)        AS max_points
FROM points_par_course;


-- ---------------------------------------------------------------------
-- 5. Course la plus longue
-- Distance_1 est la distance en mètres, stockée en texte.
-- Résultat : 30,02 km, en janvier 2026.
-- ---------------------------------------------------------------------
SELECT
    "Date de l'activité",
    round(CAST("Distance_1" AS DOUBLE) / 1000, 2) AS distance_km
FROM raw_activities
WHERE "Type d'activité" = 'Course à pied'
ORDER BY distance_km DESC
LIMIT 1;


-- ---------------------------------------------------------------------
-- 6. Intervalle entre deux points GPS
-- Il fixe la précision des chronos de sql/03_best_efforts.sql.
-- Résultat : médiane 1 s, maximum 582 s (pause), 53 écarts de plus de 10 s.
-- ---------------------------------------------------------------------
WITH ecarts AS (
    SELECT
        elapsed_s - lag(elapsed_s) OVER (PARTITION BY activity_id ORDER BY point_idx) AS ecart_s
    FROM track_points
    WHERE source = 'strava'
)
SELECT
    median(ecart_s)                          AS mediane_ecart_s,
    max(ecart_s)                             AS max_ecart_s,
    count(*) FILTER (WHERE ecart_s > 10)     AS nb_ecarts_sup_10s
FROM ecarts
WHERE ecart_s IS NOT NULL;
