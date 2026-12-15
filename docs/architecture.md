# Architecture

## Vue d'ensemble

```mermaid
flowchart LR
    subgraph Sources
        S["Export Strava<br>(figé)"]
        G["API personnelle Garmin"]
        W["Archives météo<br>Open-Meteo"]
    end
    subgraph Couches["DuckDB"]
        R["raw<br>fichiers d'origine"] --> ST["staging<br>champs autorisés, typés"]
        ST --> C["core<br>sorties, segments,<br>efforts, charge"]
        C --> M["marts<br>une table par étude<br>et par page"]
    end
    S --> R
    G --> R
    W --> R
    M --> P["Modèles Python<br>src/running/"]
    P --> M
    M --> K{"make check"}
    K --> O["OneDrive<br>puis Power BI"]
    K --> GS["Google Sheets<br>sous-ensemble public<br>puis Tableau Public"]
    M --> L["Journal des prévisions<br>hors de la base"]
    L --> M
    K --> RE["make report<br>fiches, graphiques, results.json"]
```

## Couches

| Couche | Où | Contenu | Règle |
|---|---|---|---|
| raw | `data/raw/` | Fichiers Strava, JSON et FIT Garmin, réponses météo | Jamais modifiés, jamais versionnés |
| staging | `data/staging/`, schéma `staging` | Une table par source, colonnes typées | Liste blanche de champs. Aucune position, aucun nom, aucune donnée de profil |
| core | schéma `core` | `runs`, `track_points`, `segments_1km`, `efforts`, `daily_load` | Une ligne a un sens métier unique. Toutes les sources sont fusionnées et dédoublonnées |
| marts | schéma `marts` | Tables prêtes pour chaque étude et pour Power BI | Seules ces tables sont exportées |

Les transformations entre couches sont en SQL (`sql/`). Les modèles statistiques sont en Python (`src/running/`) : ils lisent `core`, puis écrivent dans `marts`.

## Code

```
src/running/
  ingest/      strava.py, garmin.py, weather.py
  features/    heart_rate.py (prolongation, TRIMP), segments.py
  models/      fitness.py, forecast.py, endurance.py, load.py, marathon.py, stride.py,
               corrected.py (étude 2b), progression.py (courbe et calibration partagées par les études 2 et 2b),
               common.py (validation, bootstrap)
  report/      collect.py (chiffres), fiches.py (résultats des fiches), figures.py
  forecast_log.py  journal des prévisions, en ajout seulement
  publish.py   export des marts vers OneDrive
  sheets.py    sous-ensemble public vers Google Sheets (Tableau Public)
  pipeline.py  enchaîne les étapes
tests/         tests unitaires sur données synthétiques
```

## Commandes

| Commande | Rôle |
|---|---|
| `make refresh` | Collecte, transformations, modèles, contrôles, publication vers OneDrive puis Google Sheets (lancé chaque matin) |
| `make sheets` | Écrit les neuf fichiers publics dans Google Sheets, un onglet par fichier, pour Tableau Public |
| `make check` | Contrôles des données et des résultats |
| `make test` | Tests unitaires |
| `make report` | Régénère les résultats des fiches, les graphiques et `docs/results.json`. Lancé à la main, car il modifie des fichiers versionnés |
| `make privacy` | Recherche de données personnelles dans le dépôt et son historique |

## Qualité

- **Contrôles** (`make check`) : schémas, volumes, dédoublonnage, couverture du cardio, cohérence des résultats de chaque étude. Si un contrôle échoue, rien n'est publié.
- **Tests** (`make test`) : chaque calcul (TRIMP, dérive, segments, prolongation du cardio, validation) est testé sur des données inventées dont le résultat est connu.
- **Intégration continue** : GitHub Actions lance les tests et le linter à chaque envoi, sans aucune donnée personnelle.
- **Journal des prévisions** (étude 2b) : stocké hors de la base, avec une copie dans `data/raw/`. Chaque ligne porte une empreinte liée à la précédente, donc une ligne passée modifiée ou supprimée fait échouer `make check`.
- **Critères des études** : commités avant les premiers calculs. L'historique Git en fait foi.

## Confidentialité

- Les champs Garmin sensibles sont exclus dès `staging` : positions, nom du lieu, informations de compte, profil (poids, taille, horaires de sommeil).
- La position de départ n'est utilisée qu'arrondie à 0,1°, pour la requête météo, et n'est jamais exportée.
- Les données ne sont publiées sur GitHub que manuellement. Un envoi quotidien révélerait mes horaires de course.
