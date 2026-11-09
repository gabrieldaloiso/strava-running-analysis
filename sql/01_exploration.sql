-- =====================================================================
-- MISSION 1 : exploration des données brutes
-- Outil : DuckDB (make sql, puis colle tes requêtes dans un notebook de l'UI)
-- Tables : raw_activities (CSV brut, tout en texte), track_points
-- Détail des colonnes : docs/data_dictionary.md
-- =====================================================================
-- Écris une requête sous chaque question. Note la réponse en commentaire.
-- Astuce : les noms de colonnes avec espaces ou accents se mettent entre
-- guillemets doubles, par exemple "Type d'activité".

-- Q1. Combien d'activités par type d'activité ?
-- Réponse :
SELECT count (*) AS nb_activites, "Type d'activité"
FROM raw_activities
GROUP BY "Type d'activité"
ORDER BY nb_activites DESC

-- Q2. Quelle est la date de la première et de la dernière course ?
--     (la date est du texte du type '1 janv. 2026, 12:00:00', regarde juste
--     les valeurs pour l'instant, la conversion se fait en mission 2)
-- Réponse :
SELECT min(timestamp) AS first_activity, max(timestamp) AS last_activity
FROM track_points

-- Q3. Pour les courses, combien de valeurs vides dans
--     "Fréquence cardiaque moyenne", "Cadence moyenne" et
--     "Matériel utilisé pour l'activité" ?
--     Indice : count(*) - count(colonne)
-- Réponse :
SELECT
    count(*)                                           AS nb_courses,
    count(*) - count("Fréquence cardiaque moyenne")    AS nb_sans_fc,
    count(*) - count("Cadence moyenne")                AS cadence_moy_nul,
    count(*) - count("Matériel utilisé pour l'activité") AS materiel_used_nul
FROM raw_activities
WHERE "Type d'activité" = 'Course à pied'

-- Q4. Combien de points GPS par activité en moyenne, au minimum, au maximum ?
--     (table track_points)
-- Réponse :
WITH points_par_course AS (
  SELECT activity_id, COUNT(*) AS nb_points
  FROM track_points
  GROUP BY activity_id
)
SELECT
  AVG(nb_points) AS moy_points,
  MIN(nb_points) AS min_points,
  MAX(nb_points) AS max_points
FROM points_par_course

-- Q5. Quelle est la course la plus longue en distance ?
--     Indice : la colonne "Distance_1" est en mètres mais stockée en texte.
--     Il faut la convertir avec CAST(... AS DOUBLE).
-- Réponse :
SELECT "Nom de l'activité", "Date de l'activité", "Distance_1",
  ROUND(CAST("Distance_1" AS DOUBLE) / 1000, 2) AS distance_km
FROM raw_activities
WHERE "Type d'activité" = 'Course à pied'
ORDER BY distance_km DESC
LIMIT 1

-- Q6. Quel est l'intervalle typique entre deux points GPS (en secondes) ?
--     Indice : fonction de fenêtre lag() sur elapsed_s, partitionnée par activité.
--     C'est important pour la mission 4 : ça donne la précision des chronos.
-- Réponse :
WITH points_avec_ecart AS (
    SELECT 
        activity_id,
        point_idx,
        elapsed_s - LAG(elapsed_s) OVER (
            PARTITION BY activity_id 
            ORDER BY point_idx
        ) AS ecart_s
    FROM track_points
)
SELECT 
    MEDIAN(ecart_s) AS mediane_ecart_s,
    MAX(ecart_s) AS max_ecart_s,
    COUNT(*) FILTER (WHERE ecart_s > 10) AS nb_ecarts_sup_10s
FROM points_avec_ecart
WHERE ecart_s IS NOT NULL;