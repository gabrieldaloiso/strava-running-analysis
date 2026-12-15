# Dictionnaire de données

Base : `data/strava.duckdb`, reconstruite en entier par `make build`. Trois schémas :

- `staging` : une table par source, champs autorisés seulement, colonnes typées.
- `core` : sorties, points, segments, efforts et charge, toutes sources fusionnées.
- `marts` : tables prêtes pour les études et pour Power BI. Ce sont les seules exportées.

Les durées sont en secondes, les distances en mètres sauf `distance_km`, les allures en secondes par km, les intervalles (`low`, `high`) à 95 %.
Une sortie est identifiée par `run_id` : l'identifiant Strava, ou l'identifiant Garmin pour une sortie sans équivalent Strava. C'est le même nombre que `activity_id` dans les tables de la v1.

## Marts publiés vers OneDrive

`make publish` copie ces tables, un CSV par table, et affiche leurs colonnes. Format : virgule, point décimal, UTF-8, dates ISO. Les CSV ajoutent un libellé français à chaque code (`distance_label`, `distance_source_label`, `device_label`, `factor_label`, `measure_label`, `study_label`) et `run_date`, la date locale, aux tables qui ont `start_time`. Le détail colonne par colonne, et le sous-ensemble public, sont dans [tableau.md](tableau.md).

### Sorties et records

| Table | Une ligne par | Colonnes |
|---|---|---|
| `runs_clean` | sortie | `activity_id`, `start_time` (texte ISO, UTC), `name` (libellé neutre), `distance_km`, `elapsed_time_s` (pauses comprises), `moving_time_s`, `pace_s_per_km`, `elevation_gain_m`, `avg_hr`, `max_hr`, `avg_cadence_spm` (deux pieds), `gear`, `is_paused_a_lot` (temps écoulé > 1,2 × temps en mouvement), `source` (`strava` ou `garmin`), `garmin_activity_id` |
| `best_efforts` | sortie et distance | `activity_id`, `run_date`, `target_m`, `time_s`, `distance_source` (dernière colonne du CSV). Dans la base seulement : `pace_s_per_km`, `avg_hr` |
| `personal_records` | distance | `target_m`, `time_s`, `start_time`, `run_date`. Dans la base seulement : `activity_id`, `pace_s_per_km`, `distance_source` |
| `monthly_best` | distance et mois | `target_m`, `month`, `best_time_s`, `activity_id`, `distance_source`, `nb_efforts` |
| `pr_progression` | record battu | `target_m`, `start_time`, `activity_id`, `time_s`, `previous_record_s`, `gain_s`, `distance_source` |
| `pr_progression_reliable` | record battu, sans les distances `haversine` | mêmes colonnes |
| `marathon_scenarios` | scénario | `scénario`, `marathon_s`, `hypothèse`, `marathon` (texte), `allure_par_km` (texte), `hypothese_courte`, `riegel_perso_s` (contrôle de Riegel avec l'exposant personnel), `scenario_order` (1 optimiste, 2 réaliste, 3 prudent) |
| `marathon_scenarios_monthly` | mois, scénario | `month`, `scenario`, `scenario_order`, `marathon_s`, `riegel_perso_s` : le même calcul à chaque fin de mois, avec les seules données datées jusque-là. Exporté seulement dans le sous-ensemble public |

### Études

| Table | Une ligne par | Colonnes |
|---|---|---|
| `study_results` | résultat d'une étude | `study` (texte : 1, 2, 2b, 3, 4, 5), `item` (clé stable), `label`, `unit`, `value`, `low`, `high`, `n`, `criterion`, `verdict`, `note` |
| `fitness_index` | mois (étude 1) | `month`, `pace_s_per_km` (allure à 150 bpm, plat, 15 °C, 20 min après le départ), `low_s_per_km`, `high_s_per_km`, `n_segments`, `n_runs`, `best_hard_vdot` (meilleur VDOT des efforts appuyés), `is_complete` (faux pour le mois en cours) |
| `performance_forecasts` | distance et mois (étude 2) | `distance_m`, `distance_label`, `month`, `kind` (`dernier effort appuyé`, `estimation du jour` ou `prévision`), `validated`, `time_s`, `margin_s`, `low_s`, `high_s` |
| `forecast_backtest` | prévision testée sur le passé (étude 2) | `distance_m`, `origin` (mois de la prévision), `horizon` (1 à 3 mois), `run_id`, `actual_s`, `predicted_s`, `err_s` (méthode), `err_r1_s` (record à date), `err_r2_s` (dernier effort appuyé) |
| `forecast_backtest_2b` | idem, méthode corrigée (étude 2b, exploratoire) | mêmes colonnes |
| `forecast_log` | prévision enregistrée (étude 2b) | `logged_on`, `distance_m`, `horizon`, `target_month`, `predicted_s`, `r1_s`, `r2_s`, `chain` (empreinte de la ligne et de la précédente) |
| `long_run_drift` | sortie longue (étude 3) | `run_id`, `local_date`, `device`, `duration_s`, `drift_pct`, `variation` (écart type sur moyenne de la vitesse), `is_steady` |
| `intensity_monthly` | mois (étude 3) | `month`, `covered_h` (heures avec cardio), `easy_pct`, `moderate_pct`, `hard_pct`, et pour l'affichage `display_under_z1_pct`, `display_z1_pct`, `display_z2_pct`, `display_z3_pct`, `display_z4_pct`, `display_z5_pct` |
| `run_quality` | sortie (étude 4) | `run_id`, `local_date`, `n_segments`, `avg_hr`, `quality_pct` (écart de vitesse à cardio égal), `tsb`, `acwr`, `rest_days` (veille de la sortie) |
| `load_effects` | facteur et réglage du cardio de repos (étude 4) | `factor` (`tsb`, `rest`, `acwr`), `effect` (% de vitesse), `low`, `high`, `detectable` (plus petit effet détectable), `has_effect`, `hr_rest_shift` (0, -10 ou +10 bpm). **Filtrer sur `hr_rest_shift = 0`** pour le résultat principal |
| `stride_late_change` | mesure de foulée (étude 5) | `measure`, `change_pct`, `low`, `high`, `n_runs` |
| `shoe_effects` | paire de chaussures (étude 5) | `gear`, `n_runs`, `effect_pct`, `low`, `high` |
| `load_monthly` | mois | `month`, `n_runs`, `distance_km`, `trimp`, `ctl_mean`, `atl_mean`, `ctl_end`, `atl_end` (CTL et ATL en moyenne et au dernier jour connu), `is_complete` |

`fitness_model` (`term`, `coef_log_speed`, `low`, `high`) reste dans la base : coefficients du modèle de l'étude 1, non publiés.

### Journal des prévisions

`forecast_log` est la seule table qui ne vient pas d'un calcul du jour. Son fichier est `data/forecast_log/forecast_log.csv`, avec une copie dans `data/raw/forecast_log/`.
Le pipeline y ajoute une fois par jour les prévisions à 1, 2 et 3 mois. `make check` échoue si une ligne passée change ou disparaît.

## Schéma `core`

### `core.runs`

Une ligne par sortie. Pour les 41 paires Strava et Garmin, la ligne Strava est gardée et complétée par les mesures Garmin.

| Colonnes | Contenu |
|---|---|
| `run_id`, `source`, `strava_activity_id`, `garmin_activity_id` | Identifiants et origine |
| `start_time` (UTC), `local_date` (Europe/Paris) | Départ |
| `device` | `phone` (enregistrement Strava, cardio de l'Apple Watch SE 3 à partir de novembre 2025) ou `fr165` (montre Garmin) |
| `distance_km`, `elapsed_time_s`, `moving_time_s`, `pace_s_per_km`, `elevation_gain_m`, `avg_hr`, `max_hr`, `avg_cadence_spm`, `gear`, `is_paused_a_lot` | Comme `runs_clean` |
| `distance_source` | Voir plus bas |
| `temperature_c`, `humidity_pct`, `wind_kmh` | Météo au départ (Open-Meteo) |
| `aerobic_te`, `anaerobic_te`, `rpe`, `feel`, `vo2max` | Mesures et ressenti Garmin |
| `avg_power_w`, `norm_power_w`, `avg_ground_contact_ms`, `avg_stride_length_cm`, `avg_vertical_oscillation_cm`, `avg_vertical_ratio`, `power_zone1_s` à `power_zone5_s` | Foulée et puissance Garmin |
| `hr_coverage` | Part de la durée enregistrée avec un cardio |
| `trimp`, `trimp_scaled`, `trimp_estimated` | Charge de Banister. `scaled` : extrapolée à toute la durée. `estimated` : estimée par durée et vitesse, sous 50 % de couverture |

### Autres tables

| Table | Une ligne par | Colonnes |
|---|---|---|
| `track_points` | point, un par seconde en général | `run_id`, `point_idx`, `timestamp` (UTC), `elapsed_s` (pauses comprises), `altitude_m`, `distance_m` (cumulée), `heart_rate`, `cadence` (un pied), `speed_mps`, `distance_source`, `source`, `power_w`, `stance_time_ms`, `step_length_mm`, `vertical_oscillation_mm`, `vertical_ratio`, `heart_rate_filled` (interpolé sur les trous de 30 s ou moins) |
| `segments_1km` | kilomètre d'une sortie | `run_id`, `km_index`, `start_elapsed_s`, `end_elapsed_s`, `duration_s` (hors pauses de plus de 30 s), `speed_mps`, `avg_hr`, `hr_coverage`, `hr_usable` (couverture d'au moins 80 %), `grade`, `has_stop`, `local_date`, `device`, `temperature_c` |
| `efforts` | sortie et distance cible | `run_id`, `start_time`, `local_date`, `run_date`, `target_m`, `time_s`, `start_elapsed_s`, `pace_s_per_km`, `avg_hr`, `distance_source`, `device`, `best_to_date_s`, `is_hard` (effort appuyé) |
| `daily_load` | jour | `day`, `load` (TRIMP), `n_runs`, `n_scaled`, `n_estimated`, `ctl` (42 jours), `atl` (7 jours), `tsb` (CTL moins ATL), `acwr` |
| `garmin_pairs` | paire Strava et Garmin | `strava_activity_id`, `garmin_activity_id`, `start_gap_s`, `distance_gap` |

### `distance_source`

Dit comment la distance a été mesurée, pas d'où vient la ligne (c'est `source`).

| Valeur | Sorties | Signification | Fiabilité |
|---|---|---|---|
| `device` | 41 Strava et toutes les Garmin | Mesurée par la montre sur chaque point | Écart avec Strava : 0,0 % |
| `device_interpolated` | 70 | Mesurée sur environ 40 % des points (enregistrements Strava), interpolée entre les deux | Écart moyen +0,6 %, jusqu'à +5 % |
| `haversine` | 16 | Recalculée à partir des positions GPS | Écart moyen +0,8 %, jusqu'à +3,5 %. Jamais utilisée par les modèles |

## Schéma `staging`

| Table | Source |
|---|---|
| `strava_activities` | `activities.csv` de l'export figé, sans titre ni description |
| `strava_track_points` | Traces GPX et FIT de l'export, sans position |
| `garmin_activities` | Liste des courses Garmin, champs de la liste blanche, noms de colonnes d'origine |
| `garmin_track_points`, `garmin_laps` | Fichiers FIT Garmin |
| `garmin_splits` | Découpage de la sortie par Garmin (`splitType`) |
| `weather` | Archives Open-Meteo |
| `gear_overrides`, `excluded_activities` | Fichiers de `config/` |
| `mois_fr` | Mois abrégés en français, pour lire les dates de Strava |

## Problèmes de qualité connus

1. **Un doublon Strava** : `16496860446`, même course que `16774797052`, exclu par `config/excluded_activities.csv`.
2. **Une course de 0,32 km** : un enregistrement raté.
3. **Cardio partiel** sur les enregistrements Strava : aucun cardio avant novembre 2025, date de la première sortie avec l'Apple Watch SE 3. Ensuite, le cardio n'arrive qu'environ un point sur cinq. Les trous de plus de 30 s ne sont jamais comblés.
4. **Pauses** : `elapsed_s` les inclut. Les durées des segments excluent les trous de plus de 30 s.
5. **Distances `haversine`** : le bruit GPS gonfle la distance, donc les temps calculés sont un peu trop rapides.

## Confidentialité

- Tout `data/` est ignoré par Git. Aucune position n'entre dans la base.
- Les titres et descriptions Strava ne quittent pas `data/raw/strava_export/activities.csv`. Le titre Garmin, qui contient la ville, n'est jamais lu.
- Le cardio de repos et le cardio maximal restent dans `config/athlete.csv`, ignoré par Git. Aucune table ne les contient.
