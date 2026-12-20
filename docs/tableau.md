# Données pour Tableau

`make publish` copie les CSV dans `PUBLISH_DIR` (fichier `.env`), et un sous-ensemble public dans `PUBLISH_DIR/public/`. `make sheets` écrit ce sous-ensemble dans Google Sheets pour Tableau Public (voir plus bas).
Tableau Desktop Public Edition s'y connecte en fichiers texte, sans pilote DuckDB.

## Format

- Une ligne d'en-tête, virgule comme séparateur, point décimal, UTF-8.
- Dates ISO `YYYY-MM-DD`. Un mois est la date de son premier jour (`2026-12-01`).
- `start_time` est un horodatage ISO en UTC (`2026-12-14T12:48:23`). `run_date` est la date locale (Europe/Paris) de la même sortie.
- Booléens `true` et `false`. Une valeur manquante est une case vide.
- Chaque code a son libellé français dans une colonne `_label` : `distance_label` (`5 km`, `semi`), `distance_source_label`, `device_label`, `factor_label`, `measure_label`, `study_label`.
- Durées en secondes, allures en secondes par km. Dans `fitness_index`, `performance_forecasts`, `personal_records` et `marathon_scenarios` (les nouveaux onglets publics ont leur propre forme, voir plus bas), chaque colonne en secondes a deux formes lisibles à la fin du fichier :
  - une allure `x_s_per_km` donne `x_min` (minutes décimales, par exemple `6.48`, pour un axe) et `x_label` (texte `m:ss`, par exemple `6:29`, pour une étiquette) ;
  - un temps `x_s` donne `x_label` (texte `m:ss`, ou `h:mm:ss` à partir d'une heure).
  Les libellés sont du texte : trier et calculer sur la colonne en secondes ou en minutes.
- Si Tableau lit les nombres comme du texte, ouvrir les propriétés du fichier texte et choisir les paramètres régionaux « Anglais (États-Unis) » et le jeu de caractères UTF-8.

## Pages du tableau de bord

Une page lit un seul onglet public, qui contient exactement ce qu'elle montre. Records et Estimations en ont deux : l'état actuel et l'évolution par mois.

| Page | Onglets |
|---|---|
| Course à pied | `overview_kpis` |
| Volume | `volume_monthly` |
| Intensité | `intensity_monthly` |
| Cardio | `cardio_monthly` |
| Records | `personal_records`, `record_progression_monthly` |
| Estimations | `forecast_scenarios`, `forecast_scenarios_monthly` |

Les autres fichiers servent à explorer le détail.

## Sous-ensemble public (`PUBLISH_DIR/public/`)

Quatorze fichiers, à une ligne par mois ou agrégés : aucune ligne par sortie, aucun jour ni heure de sortie, aucune semaine, aucun type de séance, aucune valeur du cardio de repos ou max, aucune limite de zone. `make check`, `make sheets` et `make privacy` échouent si une de ces règles n'est pas tenue.

Les onglets du tableau de bord suivent la même forme, sauf `intensity_monthly` :

- Une durée ou une allure `x` a trois colonnes : `x_s` (secondes entières), `x_day` (secondes / 86400, pour un axe de Tableau au format durée) et `x_label` (texte `m:ss`, ou `h:mm:ss` à partir d'une heure). Une allure est par km.
- Un onglet mensuel a `month` (premier jour du mois) et `month_label` (`janv. 2026`). Aucun mois ne manque. `cardio_monthly` commence au premier mois avec cardio (novembre 2025).
- Les records excluent les efforts `haversine`.

**`overview_kpis`** : une ligne.

| Colonne | Sens |
|---|---|
| `total_km`, `n_runs` | Kilomètres et sorties de toute la période |
| `first_month_label`, `last_month_label` | Premier et dernier mois avec une sortie |
| `record_10k_*` | Record du 10 km |
| `pace150_first_*`, `pace150_last_*` | Allure à 150 bpm, en moyenne sur les 3 premiers et les 3 derniers mois complets |
| `marathon_realistic_*`, `marathon_optimistic_*`, `marathon_prudent_*` | Temps estimés du marathon (voir `forecast_scenarios`) |
| `vo2max_latest`, `vo2max_month_label` | Dernière VO2 max donnée par la montre Garmin, en nombre entier, et son mois |

**`volume_monthly`** : une ligne par mois, à zéro pour un mois sans sortie.

| Colonne | Sens |
|---|---|
| `distance_km`, `n_runs`, `longest_run_km` | Kilomètres, sorties et plus longue sortie du mois |
| `moving_time_*` | Temps en mouvement |

**`intensity_monthly`** : une ligne par mois, une colonne par zone, avec les parts en % (de 0 à 100). C'est le même contenu que le fichier complet, décrit plus bas dans Forme. Le classeur Tableau repose sur ce format, donc il ne suit pas la forme commune.

**`cardio_monthly`** : une ligne par mois.

| Colonne | Sens |
|---|---|
| `device` | `Apple Watch` ou `Garmin` : la montre de la plupart des sorties du mois |
| `pace150_*` | Allure estimée à 150 bpm, ramenée à un terrain plat et à 15 °C. C'est l'indice de `fitness_index`. Le modèle est recalculé avec toutes les sorties, donc les mois passés peuvent bouger de quelques secondes |
| `hr_ref_pace` | Moyenne du cardio moyen des sorties courues entre 4:15 et 5:15 /km (4:45, l'allure médiane des sorties avec cardio arrondie à 15 s, plus ou moins 30 s), en nombre entier. Vide sous 2 sorties |
| `n_runs_ref` | Sorties dans cette bande d'allure |
| `hr_avg`, `n_runs_hr` | Moyenne du cardio moyen de toutes les sorties avec cardio du mois, en nombre entier, et leur nombre |

**`personal_records`** : une ligne par distance.

| Colonne | Sens |
|---|---|
| `distance_label`, `distance_order` | `1 km`, `5 km`, `10 km`, `15 km`, `Semi`, `30 km`, et leur ordre |
| `time_*`, `pace_*` | Record et son allure |
| `month`, `month_label` | Mois du record |
| `target_m`, `pace_s_per_km`, `pace_min` | Anciennes colonnes, gardées pour l'ancien classeur |

**`record_progression_monthly`** : une ligne par mois et par distance, du premier record de la distance au mois en cours.

| Colonne | Sens |
|---|---|
| `distance_label`, `distance_order` | Comme dans `personal_records` |
| `time_*`, `pace_*` | Meilleur temps à la fin du mois, tous mois précédents compris, et son allure |
| `is_new_record` | Le record s'est amélioré pendant ce mois (vrai pour le premier mois) |
| `target_m`, `record_s`, `record_label`, `pace_min` | Anciennes colonnes, gardées pour l'ancien classeur |

**`forecast_scenarios`** : une ligne par distance visée (`5 km`, `10 km`, `Semi`, `30 km`, `Marathon`).

Chaque record d'une distance entre la moitié et le double de la distance visée donne une estimation par la formule de Riegel, T2 = T1 × (D2 / D1)^1,06. Il faut au moins 2 records, sinon la case est vide.

| Colonne | Sens |
|---|---|
| `target`, `target_order` | Distance visée et son ordre |
| `prudent_*`, `realiste_*`, `optimiste_*` | La plus lente, la médiane et la plus rapide des estimations |
| `record_*` | Record actuel de la distance, vide pour le marathon |

**`forecast_scenarios_monthly`** : une ligne par mois, distance visée et scénario, avec les records connus à la fin du mois. Le mois en cours est égal à `forecast_scenarios` (`make check` le vérifie).

| Colonne | Sens |
|---|---|
| `target`, `target_order` | Distance visée et son ordre |
| `scenario`, `scenario_order` | `Prudent` (1), `Réaliste` (2) ou `Optimiste` (3) |
| `time_*` | Temps estimé |
| `is_latest` | Vrai pour les lignes du mois le plus récent, faux pour les autres |

Six onglets servent encore à l'ancien classeur, et seront retirés après la reconstruction : `fitness_index`, `load_monthly`, `marathon_scenarios`, `marathon_scenarios_monthly`, `performance_forecasts` et `study_results`. Dans leurs textes, une date au jour près devient son mois (« 15 km de décembre 2026 »).

## Google Sheets pour Tableau Public

Tableau Public ne rafraîchit seul qu'une source Google Sheets, toutes les 24 heures. `make sheets`, lancé par `make refresh` après `make publish`, écrit donc les quatorze fichiers publics dans une feuille Google, un onglet par fichier, nommé comme le fichier sans `.csv` (`fitness_index`, `load_monthly`…).

- Chaque onglet est vidé puis réécrit, à la taille exacte des données, avec la ligne d'en-tête figée. Les autres onglets ne sont pas touchés.
- Une colonne dont toutes les valeurs sont des nombres est envoyée en nombres, de même pour les booléens. Une colonne de dates est envoyée en vraies dates, affichées `yyyy-mm-dd`. Toute autre colonne reste du texte (`study` mêle `1` et `2b`, les libellés `m:ss` aussi).
- La feuille est en paramètres régionaux `en_US` : point décimal.
- Le contrôle du sous-ensemble public de `make check` est refait sur chaque fichier juste avant l'envoi. Un fichier qui échoue n'est pas envoyé.
- En cas d'erreur HTTP 429 ou 5xx, l'envoi est retenté avec une attente croissante. En cas de coupure réseau ou de délai dépassé, il est retenté une fois après 60 s. Un échec arrête `make refresh` à l'étape `sheets`, et la notification macOS le signale.
- Réglages dans `.env` : `GOOGLE_SA_KEY` (clé JSON d'un compte de service, hors du dépôt, droits 600) et `PUBLIC_SHEET_ID` (identifiant de la feuille). La feuille est partagée avec le compte de service en éditeur. Aucun fichier `.json` ne peut être versionné, sauf `checks/expected.json` et `docs/results.json`, et `make privacy` échoue sur une clé privée dans un fichier suivi ou un export.
- Dans Tableau Public : se connecter à Google Sheets, choisir un onglet par source, puis cocher « Garder ces données à jour ».

Les CSV de OneDrive restent publiés, car l'ancien rapport Power BI les lit encore.

## Fichiers

### Forme

**`fitness_index.csv`** : une ligne par mois.

| Colonne | Sens | Unité |
|---|---|---|
| `month` | Mois | date |
| `pace_s_per_km` | Indice de forme : allure à 150 bpm, sur plat, à 15 °C, 20 min après le départ | s/km |
| `low_s_per_km`, `high_s_per_km` | Bornes de l'intervalle à 95 % (la bande) | s/km |
| `n_segments`, `n_runs` | Kilomètres et sorties utilisés | nombre |
| `best_hard_vdot` | Meilleur VDOT des efforts appuyés du mois | VDOT |
| `is_complete` | Faux pour le mois en cours | booléen |
| `pace_min`, `pace_label` | Indice de forme en minutes décimales et en `m:ss` | min/km, texte |
| `low_min`, `low_label`, `high_min`, `high_label` | Bornes de la bande, de même | min/km, texte |

**`intensity_monthly.csv`** (complet et public) : une ligne par mois.

| Colonne | Sens | Unité |
|---|---|---|
| `month` | Mois | date |
| `covered_h` | Temps de course avec cardio | heures |
| `easy_pct`, `moderate_pct`, `hard_pct` | Part du temps en facile, modéré et intense (trois zones personnelles) | % |
| `display_under_z1_pct`, `display_z1_pct` à `display_z5_pct` | Part du temps par zone d'affichage (50 à 90 % du cardio max), pour les graphiques seulement | % |

### Performances

**`personal_records.csv`** (fichier complet) : une ligne par distance.

| Colonne | Sens | Unité |
|---|---|---|
| `target_m`, `distance_label` | Distance et son libellé | m, texte |
| `time_s` | Record | s |
| `start_time`, `run_date` | Départ de la sortie (UTC) et sa date locale | horodatage, date |
| `time_label` | Record en `m:ss` ou `h:mm:ss` | texte |

**`performance_forecasts.csv`** : une ligne par distance et type de chiffre.

| Colonne | Sens | Unité |
|---|---|---|
| `distance_m`, `distance_label` | Distance et son libellé | m, texte |
| `month` | Mois de l'estimation | date |
| `kind` | `dernier effort appuyé` (chiffre principal, la meilleure règle sur le passé), `estimation du jour` (méthode de l'étude 2) ou `prévision` (seulement pour une distance validée) | texte |
| `validated` | La méthode de l'étude 2 est validée sur cette distance | booléen |
| `time_s` | Temps | s |
| `margin_s` | Marge d'erreur : erreur moyenne de la règle R2 pour le dernier effort appuyé, erreur du 10 km en pourcentage pour l'estimation du jour | s |
| `low_s`, `high_s` | Temps moins et plus la marge | s |
| `time_label`, `margin_label`, `low_label`, `high_label` | Les mêmes en `m:ss` ou `h:mm:ss` | texte |

**`marathon_scenarios.csv`** : une ligne par scénario.

| Colonne | Sens | Unité |
|---|---|---|
| `scénario` | `optimiste`, `réaliste` ou `prudent` | texte |
| `marathon_s`, `marathon` | Temps du marathon | s, `h:mm:ss` |
| `allure_par_km` | Allure | `mm:ss` |
| `hypothèse`, `hypothese_courte` | D'où vient le temps, en long et en court | texte |
| `riegel_perso_s` | Contrôle par la formule de Riegel avec mon exposant de fatigue | s |
| `marathon_label`, `riegel_perso_label` | Les deux temps en `h:mm:ss` | texte |
| `scenario_order` | Ordre de tri : 1 optimiste, 2 réaliste, 3 prudent | entier |

**`marathon_scenarios_monthly.csv`** (public seulement) : une ligne par mois et par scénario, depuis le premier mois où existent un effort fiable sur 5 km, 10 km, 15 km et semi, jusqu'au mois en cours. Chaque mois refait le calcul de `marathon_scenarios` avec les seules données datées jusqu'à la fin du mois. Le mois en cours a toutes les données, donc ses lignes sont celles de `marathon_scenarios.csv` (`make check` le vérifie).

| Colonne | Sens | Unité |
|---|---|---|
| `month` | Mois (son premier jour) | date |
| `scenario`, `scenario_order` | `optimiste`, `réaliste` ou `prudent`, et son ordre 1, 2, 3 | texte, entier |
| `marathon_s`, `marathon_label` | Temps du marathon | s, `h:mm:ss` |
| `marathon_h` | Le même en heures décimales, pour un axe | h |
| `pace_label` | Allure du marathon | `m:ss` par km |
| `riegel_perso_s`, `riegel_perso_label` | Contrôle de Riegel avec mon exposant de fatigue, à la même date | s, `h:mm:ss` |

Les prédictions de course de la montre Garmin ne sont pas lisibles par l'API personnelle (HTTP 404 le 15/12/2026), donc aucun scénario Garmin.

**`forecast_log.csv`** : une ligne par jour, distance et horizon. Journal en ajout seulement.

| Colonne | Sens | Unité |
|---|---|---|
| `logged_on` | Jour où la prévision a été enregistrée | date |
| `distance_m`, `distance_label` | Distance et son libellé | m, texte |
| `horizon` | Écart entre l'enregistrement et le mois visé | mois (1 à 3) |
| `target_month` | Mois visé | date |
| `predicted_s` | Prévision de la méthode corrigée | s |
| `r1_s`, `r2_s` | Règles simples : record à date, dernier effort appuyé | s |
| `chain` | Empreinte de la ligne et de la précédente | texte |

**`monthly_best.csv`** : une ligne par distance et mois.

| Colonne | Sens | Unité |
|---|---|---|
| `target_m`, `distance_label` | Distance et son libellé | m, texte |
| `month` | Mois | date |
| `best_time_s` | Meilleur temps du mois | s |
| `activity_id` | Sortie de ce meilleur temps | identifiant |
| `distance_source`, `distance_source_label` | Mesure de la distance : `device` (mesurée), `device_interpolated` (interpolée), `haversine` (recalculée par GPS) | code, texte |
| `nb_efforts` | Efforts du mois sur cette distance | nombre |

**`pr_progression.csv`** et **`pr_progression_reliable.csv`** : une ligne par record battu. La version `reliable` exclut les distances `haversine`.

| Colonne | Sens | Unité |
|---|---|---|
| `target_m`, `distance_label` | Distance et son libellé | m, texte |
| `start_time`, `run_date` | Départ (UTC) et date locale | horodatage, date |
| `activity_id` | Sortie | identifiant |
| `time_s`, `previous_record_s`, `gain_s` | Nouveau record, ancien record, gain | s |
| `distance_source`, `distance_source_label` | Mesure de la distance | code, texte |

**`best_efforts.csv`** : une ligne par sortie et distance. `distance_source` reste la dernière colonne.

| Colonne | Sens | Unité |
|---|---|---|
| `activity_id`, `run_date` | Sortie et date locale | identifiant, date |
| `target_m`, `distance_label` | Distance et son libellé | m, texte |
| `time_s` | Meilleur temps sur cette distance dans la sortie | s |
| `distance_source_label`, `distance_source` | Mesure de la distance | texte, code |

**`forecast_backtest.csv`** et **`forecast_backtest_2b.csv`** : une ligne par prévision rejouée sur le passé et effort appuyé (études 2 et 2b).

| Colonne | Sens | Unité |
|---|---|---|
| `distance_m`, `distance_label` | Distance et son libellé | m, texte |
| `origin` | Mois où la prévision est faite | date |
| `horizon` | Écart avec le mois de l'effort | mois |
| `run_id` | Sortie de l'effort | identifiant |
| `actual_s`, `predicted_s` | Temps réel et prévu | s |
| `err_s`, `err_r1_s`, `err_r2_s` | Erreur absolue de la méthode, de R1 et de R2 | s |

### Charge

**`load_monthly.csv`** : une ligne par mois.

| Colonne | Sens | Unité |
|---|---|---|
| `month` | Mois | date |
| `n_runs`, `distance_km` | Sorties et kilomètres du mois | nombre, km |
| `trimp` | Charge du mois (TRIMP de Banister) | TRIMP |
| `ctl_mean`, `atl_mean` | Forme de fond (42 jours) et fatigue (7 jours), en moyenne sur le mois | TRIMP par jour |
| `ctl_end`, `atl_end` | Les mêmes au dernier jour connu du mois | TRIMP par jour |
| `is_complete` | Faux pour le mois en cours | booléen |

**`run_quality.csv`** : une ligne par sortie (étude 4).

| Colonne | Sens | Unité |
|---|---|---|
| `run_id`, `local_date` | Sortie et date locale | identifiant, date |
| `n_segments` | Kilomètres avec cardio utilisable | nombre |
| `avg_hr` | Cardio moyen de ces kilomètres | bpm |
| `quality_pct` | Écart de vitesse à cardio égal, par rapport au modèle | % |
| `tsb`, `acwr`, `rest_days` | Fraîcheur, rapport aigu sur chronique et jours de repos, la veille | TRIMP, ratio, jours |

**`load_effects.csv`** : une ligne par facteur et réglage du cardio de repos (étude 4). Filtrer sur `hr_rest_shift = 0` pour le résultat principal.

| Colonne | Sens | Unité |
|---|---|---|
| `factor`, `factor_label` | `tsb`, `rest` ou `acwr`, et son libellé | code, texte |
| `effect`, `low`, `high` | Effet sur la vitesse à cardio égal et son intervalle à 95 % | % |
| `detectable` | Plus petit effet que les données peuvent détecter | % |
| `has_effect` | Le critère de l'étude est rempli | booléen |
| `hr_rest_shift` | Réglage du cardio de repos : 0, -10 ou +10 | bpm |

### Études

**`study_results.csv`** : une ligne par résultat d'étude.

| Colonne | Sens | Unité |
|---|---|---|
| `study`, `study_label` | Étude (`1`, `2`, `2b`, `3`, `4`, `5`) et son nom | code, texte |
| `item` | Clé stable du résultat | code |
| `label` | Ce qui est mesuré | texte |
| `unit` | Unité de `value`, `low` et `high` | texte |
| `value`, `low`, `high` | Valeur et intervalle à 95 % | selon `unit` |
| `n` | Taille de l'échantillon | nombre |
| `criterion` | Critère fixé avant le calcul | texte |
| `verdict` | Verdict du jour | texte |
| `note` | Détail | texte |

**`long_run_drift.csv`** : une ligne par sortie longue (étude 3).

| Colonne | Sens | Unité |
|---|---|---|
| `run_id`, `local_date` | Sortie et date locale | identifiant, date |
| `device`, `device_label` | Capteur de cardio | code, texte |
| `duration_s` | Durée enregistrée | s |
| `drift_pct` | Dérive cardiaque entre les deux moitiés | % |
| `variation` | Écart type sur moyenne de la vitesse par km | ratio |
| `is_steady` | Allure assez régulière pour mesurer la dérive | booléen |

**`stride_late_change.csv`** : une ligne par mesure de foulée (étude 5).

| Colonne | Sens | Unité |
|---|---|---|
| `measure`, `measure_label` | Mesure et son libellé | code, texte |
| `change_pct`, `low`, `high` | Changement du dernier quart contre le premier, à vitesse égale, et son intervalle | % |
| `n_runs` | Sorties longues utilisées | nombre |

**`shoe_effects.csv`** : une ligne par paire de chaussures (étude 5).

| Colonne | Sens | Unité |
|---|---|---|
| `gear` | Chaussures | texte |
| `n_runs` | Sorties | nombre |
| `effect_pct`, `low`, `high` | Écart de vitesse à cardio égal contre la paire de référence (vide pour elle) | % |

### Sorties

**`runs_clean.csv`** : une ligne par sortie. Colonnes du contrat de `CLAUDE.md`, puis `run_date`.

| Colonne | Sens | Unité |
|---|---|---|
| `activity_id`, `garmin_activity_id` | Identifiants Strava et Garmin | identifiant |
| `start_time`, `run_date` | Départ (UTC) et date locale | horodatage, date |
| `name` | Libellé neutre `Course à pied` | texte |
| `distance_km` | Distance | km |
| `elapsed_time_s`, `moving_time_s` | Temps écoulé (pauses comprises) et en mouvement | s |
| `pace_s_per_km` | Allure en mouvement | s/km |
| `elevation_gain_m` | Dénivelé positif | m |
| `avg_hr`, `max_hr` | Cardio moyen et maximal de la sortie | bpm |
| `avg_cadence_spm` | Cadence | pas par minute |
| `gear` | Chaussures | texte |
| `is_paused_a_lot` | Temps écoulé supérieur à 1,2 fois le temps en mouvement | booléen |
| `source` | Origine de la ligne : `strava` ou `garmin` | texte |
