# Analyse de mes données de course à pied

Projet de data analyse de bout en bout sur mes propres données de course (Strava puis Garmin, 137 sorties, 1 218 km).
Pipeline automatisé : ingestion, DuckDB, SQL, contrôles qualité, publication quotidienne vers un tableau de bord Power BI.
Prévisions de performance validées honnêtement : backtest glissant contre une référence naïve, et une prévision n'est publiée que si elle bat cette référence.

## Tableau de bord

**Performances** : record fiable et allure pour la distance choisie, avec la progression du record dans le temps.
![Performances](docs/img/performances.png)

**Prévisions** : fourchette marathon en trois scénarios, projection du 5 km à 3 mois et erreurs du backtest.
![Prévisions](docs/img/previsions.png)

**Entraînement** : kilomètres courus par mois, de septembre 2025 à novembre 2026.
![Entraînement](docs/img/entrainement.png)

[Rapport complet (PDF)](docs/dashboard.pdf)

## Architecture

```mermaid
flowchart LR
    A["Export Strava<br>(figé, 09/2025 à 10/2026)"] --> R["Zone raw<br>data/raw/"]
    G["Garmin Connect<br>Personal API"] -->|make ingest| R
    R --> S["Staging<br>parquet"]
    S -->|build.py| D[("DuckDB")]
    D --> Q["SQL 02 à 04<br>runs_clean, best_efforts,<br>records"]
    Q --> N["Modèles Python<br>src/running/models"]
    Q --> E["Exports CSV"]
    N --> E
    E --> C{"make check"}
    C -->|make publish| O["OneDrive"]
    O --> P["Power BI<br>(service web)"]
```

Un agent launchd (macOS) lance `make refresh` chaque jour à 6 h, ou au premier réveil après 6 h. Il ne tourne qu'une fois par jour, attend le réseau, s'arrête à la première erreur et affiche une notification en cas d'échec.

## Résultats clés

Données au 28/11/2026.

**Records fiables** (traces haversine exclues)

| Distance | Temps | Date |
|---|---|---|
| 1 km | 3:33 | 04/10/2026 |
| 5 km | 19:29 | 14/09/2026 |
| 10 km | 40:36 | 21/11/2026 |
| 15 km | 1:11:07 | 14/10/2026 |
| Semi | 1:51:31 | 15/05/2026 |
| 30 km | 2:46:22 | 03/11/2026 |

**Marathon** : 3:32:37 (optimiste), **3:59:08 (réaliste)**, 4:17:55 (prudent), soit 5:02, 5:40 et 6:07 par km. Contrôle Riegel (exposant 1,06) depuis le 30 km du 03/11/2026 : 3:58:50, bien dans la fourchette.

**Projection 5 km à 3 mois** : 17:58 en février 2027, intervalle 17:26 à 18:30 (± MAE du backtest, borne haute plafonnée au record actuel).

**Validation** (backtest glissant, horizons 1 à 3 mois, 18 prévisions par distance)

| Distance | MAE méthode | MAE référence (record à date) | Statut |
|---|---|---|---|
| 5 km | 32,1 s | 45,5 s | Validé, projection publiée |
| 10 km | 121,2 s | 119,8 s | Non validé, ne bat pas la référence |
| Semi | 624,4 s | 91,8 s | Non validé, ne bat pas la référence |

## Méthodes

- **Meilleurs efforts** : `ASOF JOIN` DuckDB sur les points GPS cumulés pour trouver le segment le plus rapide de 1 à 30 km dans chaque sortie.
- **Dédoublonnage Strava et Garmin** : 41 paires appariées sur l'heure de départ (écart de 0 s) et la distance, le nombre de paires est contrôlé.
- **Filtre de fiabilité** : les distances calculées par haversine (GPS sans distance de la montre) sont exclues des records et des modèles.
- **Indice de forme** : meilleur VDOT mensuel converti en temps, validé par backtest glissant contre la référence naïve « record à date ».
- **Scénarios marathon** : règles fixes (VDOT, médiane et minimum des variantes Vickers et Vertosick), entrées choisies automatiquement sur les 12 dernières semaines complètes.

## Qualité des données

- `make check` : contrôles automatiques sur les exports (schéma, volumes, appariement, cohérence des records et des prévisions), exécutés à chaque mise à jour.
- `make privacy` : recherche des noms d'activités Strava dans les fichiers suivis, tout l'historique Git et les exports.
- SQL idempotent : chaque script recrée ses vues et ses exports, une relance donne le même résultat.
- Avertissement non bloquant quand une sortie Garmin n'a pas de chaussures renseignées dans `config/gear_overrides.csv`.

## Lancer le projet

```bash
make setup                 # environnement virtuel et dépendances
cp .env.example .env       # puis renseigner PUBLISH_DIR (dossier lu par Power BI)
cp config/athlete.example.csv config/athlete.csv   # puis mettre son cardio de repos et max (reste local)
# clé API Garmin dans ~/.config/garmin/connect-personal-api-key (jamais dans le dépôt)
make refresh               # ingestion, build, SQL, modèles, contrôles, publication
make test                  # linter et tests unitaires sur données synthétiques
make schedule-install      # agent launchd quotidien (macOS)
```

## Limites

- Les temps viennent d'efforts à l'entraînement, pas de courses officielles.
- Les pauses sont incluses dans les meilleurs efforts.
- Les anciennes traces sans distance de la montre (haversine) sont exclues, ce qui réduit l'historique fiable.
- Les prévisions 10 km et semi ne sont pas validées, donc pas publiées.
- L'effet du volume d'entraînement ne vient que des coefficients publiés de Vickers et Vertosick, il n'est pas mesuré sur mes données.
- L'analyse Excel de l'entraînement n'a pas été recalculée avec les données Garmin.

## Structure

```
config/        exclusions, chaussures, modèle de l'agent launchd
sql/           vues runs_clean, best_efforts, records et progression
src/           ingestion Garmin, build DuckDB, refresh, publish
notebooks/     exemple de lecture de la base
tests/         tests unitaires sur données synthétiques
checks/        make check et audit de confidentialité
excel/         analyse de l'entraînement (Power Query)
docs/          dictionnaire de données, captures, rapport PDF
data/          raw, staging, exports (non versionné)
```

## Confidentialité

Aucune coordonnée GPS ni carte, aucun nom d'activité, et aucune donnée brute dans le dépôt. Le dossier `data/`, les logs, le fichier `.env`, la clé API et le jeton ne sont jamais commités.
