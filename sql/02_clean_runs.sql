-- =====================================================================
-- MISSION 2 bis : le même nettoyage qu'en Power Query, mais en SQL
-- Résultat : vue runs_clean (128 courses, 13 colonnes du contrat)
-- puis réconciliation avec data/exports/runs_clean.csv (0 écart).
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
-- 2. Vue runs_clean
-- Étage 1 (base) : filtre, conversions de types et date en texte ISO.
-- Étage 2 : colonnes calculées à partir de distance_km.
-- La date brute a la forme '1 janv. 2026, 12:00:00'.
-- Le LEFT JOIN garde une course même si son mois est mal orthographié.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW runs_clean AS
WITH base AS (
    SELECT
        CAST("ID de l'activité" AS BIGINT) AS activity_id,
        replace(split_part("Date de l'activité", ' ', 3), ',', '')
            || '-' || mois_fr.mois_num
            || '-' || lpad(split_part("Date de l'activité", ' ', 1), 2, '0')
            || 'T' || split_part("Date de l'activité", ' ', 4) AS start_time,
        "Nom de l'activité" AS name,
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
-- 3. Réconciliation avec l'export Power Query
-- Le CSV vient d'Excel en français. Trois différences de forme à corriger :
--   distance_km et elevation_gain_m ont une virgule décimale
--   is_paused_a_lot vaut VRAI ou FAUX
--   start_time est lu comme une date/heure et non comme du texte
-- Le FULL OUTER JOIN garde aussi les courses présentes d'un seul côté.
-- IS DISTINCT FROM compare correctement les valeurs vides.
-- Résultat attendu : 14 lignes avec nb_ecarts = 0 partout.
-- Résultat obtenu le 15 nov. 2026 : 0 écart sur les 14 contrôles.
-- ---------------------------------------------------------------------
WITH pq AS (
    SELECT
        activity_id,
        start_time,
        name,
        CAST(replace(distance_km, ',', '.') AS DOUBLE) AS distance_km,
        elapsed_time_s,
        moving_time_s,
        pace_s_per_km,
        CAST(replace(elevation_gain_m, ',', '.') AS DOUBLE) AS elevation_gain_m,
        avg_hr,
        max_hr,
        avg_cadence_spm,
        gear,
        is_paused_a_lot = 'VRAI' AS is_paused_a_lot
    FROM read_csv('data/exports/runs_clean.csv')
),
ecarts AS (
    SELECT
        count(*) FILTER (WHERE s.activity_id IS NULL) AS absente_du_sql,
        count(*) FILTER (WHERE p.activity_id IS NULL) AS absente_du_csv,
        count(*) FILTER (WHERE CAST(s.start_time AS TIMESTAMP) IS DISTINCT FROM p.start_time) AS start_time,
        count(*) FILTER (WHERE s.name IS DISTINCT FROM p.name) AS name,
        count(*) FILTER (WHERE s.distance_km IS DISTINCT FROM p.distance_km) AS distance_km,
        count(*) FILTER (WHERE s.elapsed_time_s IS DISTINCT FROM p.elapsed_time_s) AS elapsed_time_s,
        count(*) FILTER (WHERE s.moving_time_s IS DISTINCT FROM p.moving_time_s) AS moving_time_s,
        count(*) FILTER (WHERE s.pace_s_per_km IS DISTINCT FROM p.pace_s_per_km) AS pace_s_per_km,
        count(*) FILTER (WHERE s.elevation_gain_m IS DISTINCT FROM p.elevation_gain_m) AS elevation_gain_m,
        count(*) FILTER (WHERE s.avg_hr IS DISTINCT FROM p.avg_hr) AS avg_hr,
        count(*) FILTER (WHERE s.max_hr IS DISTINCT FROM p.max_hr) AS max_hr,
        count(*) FILTER (WHERE s.avg_cadence_spm IS DISTINCT FROM p.avg_cadence_spm) AS avg_cadence_spm,
        count(*) FILTER (WHERE s.gear IS DISTINCT FROM p.gear) AS gear,
        count(*) FILTER (WHERE s.is_paused_a_lot IS DISTINCT FROM p.is_paused_a_lot) AS is_paused_a_lot
    FROM runs_clean AS s
    FULL OUTER JOIN pq AS p ON s.activity_id = p.activity_id
)
UNPIVOT ecarts ON COLUMNS(*) INTO NAME colonne VALUE nb_ecarts;