# Dictionnaire de données

Base : `data/strava.duckdb`, générée par `make build`. Quatre tables brutes, aucune transformation métier :

- `raw_activities` et `track_points` : export Strava figé, de septembre 2025 à octobre 2026.
- `raw_garmin_activities` et `raw_garmin_track_points` : API Garmin Connect, à partir du 2026-08-13, mises à jour par `make ingest`.

Les vues de nettoyage et d'analyse (`runs_clean`, `best_efforts`, etc.) sont créées par `sql/02` à `sql/04`.

## Table `raw_activities`

Le fichier `activities.csv` de l'export Strava, chargé **tel quel, toutes colonnes en texte** (`VARCHAR`).
133 lignes, 104 colonnes, en français. Les types sont convertis dans `sql/02_clean_runs.sql`.

Les colonnes en double dans le CSV sont suffixées `_1` dans DuckDB (et `.1` dans pandas, `_1` ou `.1` selon la version de Power Query).

| Colonne | Contenu | Exemple | Remarque |
|---|---|---|---|
| `ID de l'activité` | Identifiant unique | `21931719359` | Clé de jointure avec `track_points.activity_id` |
| `Date de l'activité` | Date et heure de départ, **UTC** | `1 janv. 2026, 12:00:00` | Mois abrégés en français : `janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.` |
| `Nom de l'activité` | Titre donné sur Strava | `Afternoon Run` | |
| `Type d'activité` | Sport | `Course à pied` | Aussi `Marche` (3) et `Vélo` (1) |
| `Distance` | Distance en **km**, virgule décimale | `10,07` | Texte arrondi, à ne pas utiliser |
| `Distance_1` | Distance en **mètres** | `10070.8` | La bonne colonne de distance |
| `Temps écoulé` | Durée totale en secondes, pauses comprises | `2779` | |
| `Durée de déplacement` | Durée en mouvement, en secondes | `2779.0` | La bonne colonne pour une allure |
| `Dénivelé positif` | D+ en mètres | `122.0` | |
| `Fréquence cardiaque moyenne` | bpm | `153.0` | Vide sur 12 courses |
| `Fréquence cardiaque max.` | bpm | `191.0` | |
| `Cadence moyenne` | Pas par minute **d'un seul pied** | `80.0` | × 2 pour la cadence réelle. Remplie sur 41 courses seulement |
| `Effort relatif` | Score d'effort Strava basé sur la FC | `153.0` | |
| `Matériel utilisé pour l'activité` | Chaussures | `ASICS Novablast 6` | Rempli sur 72 courses |
| `Nom du fichier` | Chemin de la trace GPS dans l'export | `activities/21931719359.fit.gz` | |

Colonnes vides sur toutes les courses (inutiles) : `Compétition`, `Type`, `Sortie longue`, `Temps enregistré par le chronomètre`.

## Table `track_points`

Une ligne par point GPS enregistré, un point par seconde en général.
Strava : 128 traces, environ 347 000 lignes. `sql/02_clean_runs.sql` y ajoute les points des courses Garmin seules (`source = 'garmin'`, sans `lat` ni `lon`).

| Colonne | Type | Contenu |
|---|---|---|
| `activity_id` | BIGINT | Identifiant de la course |
| `point_idx` | BIGINT | Numéro du point dans la course, à partir de 0 |
| `timestamp` | TIMESTAMPTZ | Horodatage UTC |
| `elapsed_s` | DOUBLE | Secondes depuis le premier point de la course (pauses comprises) |
| `lat`, `lon` | DOUBLE | Position en degrés |
| `altitude_m` | DOUBLE | Altitude en mètres |
| `distance_m` | DOUBLE | **Distance cumulée** depuis le départ, en mètres. Toujours croissante |
| `heart_rate` | DOUBLE | bpm |
| `cadence` | DOUBLE | Pas par minute d'un seul pied (comme dans le CSV) |
| `speed_mps` | DOUBLE | Vitesse instantanée en m/s, quand la montre la fournit |
| `distance_source` | VARCHAR | D'où vient `distance_m`, voir ci-dessous |
| `source` | VARCHAR | Origine de la ligne : `strava` ou `garmin` |

### `distance_source`

Répartition sur les traces Strava. Toutes les traces Garmin sont `device`.

| Valeur | Courses | Signification | Fiabilité |
|---|---|---|---|
| `device` | 41 | Distance mesurée par la montre sur chaque point | Écart avec Strava : 0,0 % |
| `device_interpolated` | 70 | Distance mesurée sur environ 40 % des points seulement (enregistrement téléphone), interpolée dans le temps entre les deux | Écart moyen +0,6 %, jusqu'à +5 % |
| `haversine` | 16 | Aucune distance dans le fichier (9 GPX et 7 FIT). Recalculée à partir des positions GPS | Écart moyen +0,8 %, jusqu'à +3,5 %. Le bruit GPS gonfle la distance |

## Table `raw_garmin_activities`

Une ligne par course Garmin (Forerunner 165), lue depuis `data/staging/garmin_activities.parquet`.
51 lignes au 2026-11-28, dont 41 en double avec Strava (table `garmin_pairs`).
Seuls les champs de la liste blanche de `src/garmin/ingest.py` sont gardés. Aucune coordonnée GPS, aucun champ du propriétaire.

| Colonne | Type | Contenu |
|---|---|---|
| `activityId` | BIGINT | Identifiant Garmin. Devient `activity_id` des courses Garmin seules et `garmin_activity_id` dans `runs_clean` |
| `activityName` | VARCHAR | Titre Garmin. Contient la ville, jamais utilisé |
| `startTimeGMT` | VARCHAR | Départ en UTC, `YYYY-MM-DD HH:MM:SS`. Sert à l'appariement avec Strava |
| `startTimeLocal` | VARCHAR | Départ en heure de Paris |
| `distance` | DOUBLE | Distance en mètres |
| `duration`, `elapsedDuration`, `movingDuration` | DOUBLE | Durées en secondes. `elapsedDuration` inclut les pauses |
| `averageHR`, `maxHR` | DOUBLE | bpm |
| `elevationGain` | DOUBLE | D+ en mètres |
| `averageRunningCadenceInStepsPerMinute` | DOUBLE | Cadence en pas par minute, déjà pour les deux pieds |
| `fastestSplit_1000`, `fastestSplit_1609`, `fastestSplit_5000`, `fastestSplit_10000` | DOUBLE | Meilleurs temps Garmin en secondes. Non utilisés, les efforts sont recalculés par `sql/03` |
| `typeKey` | VARCHAR | Type d'activité Garmin. `ingest.py` ne garde que la course à pied |

La correspondance avec les colonnes de `runs_clean` est dans `sql/02_clean_runs.sql` (CTE `garmin_only`).

## Table `raw_garmin_track_points`

Une ligne par point des fichiers FIT Garmin, lue depuis `data/staging/garmin_track_points.parquet`. Mêmes colonnes que `track_points`, sans `lat`, `lon` ni `source`.
`distance_source` vaut toujours `device`. Seuls les points des courses Garmin seules sont copiés dans `track_points`. Pour les 41 paires, les points Strava sont gardés.

## Problèmes de qualité connus

Problèmes connus de l'export Strava brut :

1. **Une course sans trace** : `16496860446`. Elle est dans `raw_activities` mais pas dans `track_points`. C'est un doublon de `16774797052`, exclu via `config/excluded_activities.csv`.
2. **Une course de 0,32 km** : manifestement un enregistrement raté.
3. **FC partielle** : 11 traces sans aucune FC, et environ 70 traces où la FC n'est présente que sur une partie des points (enregistrement téléphone, ceinture qui décroche).
4. **Points sans position GPS** : environ 4 500 points ont `lat` et `lon` vides (perte de signal). La distance reste renseignée.
5. **Pauses** : l'écart entre deux points peut atteindre près de 10 minutes (feu rouge, pause). `elapsed_s` les inclut.
6. **Distances recalculées** : les efforts calculés sur des traces `haversine` sont probablement un peu trop rapides.

## Confidentialité

`lat` et `lon` révèlent le lieu de départ des courses, souvent le domicile. Tout `data/` est dans le `.gitignore`.
Aucune carte ni coordonnée n'est publiée dans le README, le dashboard, les exports ou une capture d'écran.
Les noms et descriptions d'activités Strava restent dans `raw_activities`. `activityName` côté Garmin contient la ville et n'est jamais utilisé.
