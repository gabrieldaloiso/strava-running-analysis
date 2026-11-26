-- =====================================================================
-- MISSION 5 : records personnels et leur progression
-- Outil : DuckDB. Concepts : fonctions de fenêtre cumulatives.
-- Entrée : la vue best_efforts (mission 4) jointe à runs_clean pour la date.
-- Prérequis : lancer sql/02_clean_runs.sql puis sql/03_best_efforts.sql.
-- Le fichier peut être relancé en entier sans erreur.
-- =====================================================================


-- ---------------------------------------------------------------------
-- 5a. Vue personal_records
-- Pour chaque distance cible, le meilleur temps de tout l'historique.
-- row_number() numérote les efforts de chaque distance du plus rapide au plus lent.
-- En cas d'égalité, la course la plus ancienne passe devant.
-- QUALIFY garde le numéro 1 de chaque distance.
-- start_time vient de runs_clean. C'est du texte au format ISO.
-- Current results: run make check.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW personal_records AS
SELECT
    b.target_m,
    b.time_s,
    r.start_time,
    b.activity_id,
    b.pace_s_per_km,
    b.distance_source
FROM best_efforts AS b
JOIN runs_clean AS r
    ON r.activity_id = b.activity_id
QUALIFY row_number() OVER (
    PARTITION BY b.target_m
    ORDER BY b.time_s, r.start_time
) = 1;


-- ---------------------------------------------------------------------
-- 5b. Vue pr_progression
-- Pour chaque distance cible, les courses où le record a été battu, dans l'ordre.
-- Le min en fenêtre regarde toutes les courses précédentes de la même distance.
-- Le cadre va de la première course (UNBOUNDED PRECEDING) à la course d'avant (1 PRECEDING).
-- La course actuelle est exclue. previous_record_s est donc le record avant cette course.
-- La CTE est nécessaire car WHERE s'exécute avant les fonctions de fenêtre.
-- La première course d'une distance compte comme premier record. Son gain reste NULL.
-- Une égalité avec l'ancien record ne compte pas comme un nouveau record.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW pr_progression AS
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
    FROM best_efforts AS b
    JOIN runs_clean AS r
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
-- 5b bis. Vue pr_progression_reliable
-- Same logic and columns as pr_progression, used by the dashboard.
-- Haversine efforts are removed before the window, so they never count as a record.
-- previous_record_s and gain_s refer to the previous reliable record.
-- pr_progression stays unchanged because the Mission 5 checks depend on it.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW pr_progression_reliable AS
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
    FROM best_efforts AS b
    JOIN runs_clean AS r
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
-- 5c. Vue monthly_best
-- Meilleur temps par distance et par mois. Série utilisée pour les prévisions (mission 6).
-- start_time est converti en TIMESTAMP puis ramené au premier jour du mois.
-- arg_min donne l'activité et la source de distance du meilleur temps du mois.
-- nb_efforts indique sur combien de courses le meilleur temps du mois est calculé.
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW monthly_best AS
SELECT
    b.target_m,
    CAST(date_trunc('month', CAST(r.start_time AS TIMESTAMP)) AS DATE) AS month,
    min(b.time_s) AS best_time_s,
    arg_min(b.activity_id, b.time_s) AS activity_id,
    arg_min(b.distance_source, b.time_s) AS distance_source,
    count(*) AS nb_efforts
FROM best_efforts AS b
JOIN runs_clean AS r
    ON r.activity_id = b.activity_id
GROUP BY b.target_m, month;


-- ---------------------------------------------------------------------
-- Livrables
-- personal_records.csv est contrôlé par make check.
-- monthly_best.csv servira en mission 6.
-- pr_progression.csv servira pour la courbe en escalier du dashboard.
-- Current results: run make check.
-- ---------------------------------------------------------------------
COPY (
    SELECT target_m, time_s, start_time
    FROM personal_records
    ORDER BY target_m
) TO 'data/exports/personal_records.csv' (HEADER);

COPY (
    SELECT *
    FROM monthly_best
    ORDER BY target_m, month
) TO 'data/exports/monthly_best.csv' (HEADER);

COPY (
    SELECT *
    FROM pr_progression
    ORDER BY target_m, start_time
) TO 'data/exports/pr_progression.csv' (HEADER);

-- Reliable progression for the dashboard step chart. No haversine effort.
COPY (
    SELECT *
    FROM pr_progression_reliable
    ORDER BY target_m, start_time
) TO 'data/exports/pr_progression_reliable.csv' (HEADER);


-- ---------------------------------------------------------------------
-- Contrôles
-- Une ligne par distance.
-- Current results: run make check.
-- last_pr_s et best_month_s doivent être égaux à record_s.
-- ---------------------------------------------------------------------
WITH progression AS (
    SELECT target_m, count(*) AS nb_pr, min(time_s) AS last_pr_s
    FROM pr_progression
    GROUP BY target_m
),
months AS (
    SELECT
        target_m,
        count(*) AS nb_months,
        sum(nb_efforts) AS nb_efforts,
        min(best_time_s) AS best_month_s
    FROM monthly_best
    GROUP BY target_m
)
SELECT
    pr.target_m,
    pr.time_s AS record_s,
    p.nb_pr,
    p.last_pr_s,
    m.nb_months,
    m.nb_efforts,
    m.best_month_s
FROM personal_records AS pr
JOIN progression AS p
    ON p.target_m = pr.target_m
JOIN months AS m
    ON m.target_m = pr.target_m
ORDER BY pr.target_m;