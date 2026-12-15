# Ce que mes données de course disent de ma progression

Je cours depuis septembre 2025. Ce projet répond à quatre questions avec mes propres données : {{n_runs}} sorties, {{km_total}} km, du {{first_run_date}} au {{last_run_date}}.

1. **Est-ce que je progresse vraiment**, à effort égal ?
2. **Qu'est-ce qui me limite**, et ma façon de m'entraîner est-elle la bonne ?
3. **La fatigue et le repos** changent-ils mes performances ?
4. **Quel temps puis-je viser** sur 5 km, 10 km, semi et marathon ?

Chaque question est une étude dont le critère de réussite a été écrit et commité **avant** le premier calcul ({{preregistration_commit}}, le {{preregistration_date}}). Un résultat qui ne remplit pas son critère est publié comme tel.

*Chiffres générés automatiquement le {{report_date}}.*

## En bref

{{headline_fitness}}

{{headline_intensity}}

{{headline_endurance}}

{{headline_load}}

{{headline_forecast}}

{{headline_marathon}}

## Mes records

{{records_table}}

## Comment je mesure ma forme

Un record ne bouge que les jours où je cours à fond. Ma forme, elle, se mesure à **chaque sortie** : c'est la vitesse que je tiens à une fréquence cardiaque donnée. Un modèle statistique compare chaque kilomètre couru dans les mêmes conditions (150 bpm, terrain plat, 15 °C, 20 minutes après le départ). La chaleur vient des archives météo, la pente de la trace GPS.

{{figure_fitness}}

## Résultats des études

{{studies_table}}

Le détail de chaque étude (question, méthode, critère, résultat) est dans [docs/etudes/](docs/etudes/).

## Ce que j'en fais

{{action_intensity}}

{{action_forecast}}

## Architecture

```mermaid
flowchart LR
    S["Export Strava"] --> R["raw"]
    G["API Garmin"] --> R
    W["Archives météo"] --> R
    R --> ST["staging"] --> C["core"] --> M["marts"]
    M <--> P["Modèles Python"]
    M --> K{"{{n_checks}} contrôles"}
    K --> PB["Power BI"]
    K --> RE["README et fiches"]
```

1. **Collecte** chaque matin : sorties Garmin (cardio seconde par seconde, cadence, foulée, puissance), historique Strava, météo.
2. **Transformations en SQL** dans DuckDB, en trois couches : données nettoyées, tables métier (sorties, kilomètres, efforts, charge quotidienne), tables d'analyse.
3. **Modèles en Python** : indice de forme, charge d'entraînement (TRIMP de Banister), dérive cardiaque, prévisions validées en rejouant le passé.
4. **{{n_checks}} contrôles automatiques** : si un seul échoue, rien n'est publié.
5. **Publication** vers Power BI, et ce README régénéré par `make report`.

Détail : [docs/architecture.md](docs/architecture.md).

## Rigueur

- **Pré-enregistrement** : les critères sont commités avant les résultats, et les amendements sont datés et faits avant tout résultat de l'étude concernée ([docs/etudes/README.md](docs/etudes/README.md)).
- **Prévisions suivies dans le temps** : chaque jour, les prévisions sont ajoutées à un journal qu'on ne réécrit jamais ([docs/forecast_log.csv](docs/forecast_log.csv)). Elles seront jugées sur mes futurs efforts.
- **{{n_tests}} tests unitaires** sur données synthétiques, lancés par GitHub Actions à chaque envoi.
- **Incertitude** : chaque effet est donné avec son intervalle à 95 %.

## Outils

DuckDB et SQL, Python (pandas, statsmodels, SciPy), Power BI, Make, launchd, GitHub Actions.
Le dossier `excel/` contient une étude ponctuelle de l'entraînement faite dans Excel (Power Query, tableaux croisés dynamiques), sur l'export Strava de septembre 2025 à octobre 2026.

## Lancer le projet

```bash
make setup                                       # environnement Python
cp .env.example .env                             # dossier de publication pour Power BI
cp config/athlete.example.csv config/athlete.csv # cardio de repos et cardio max (reste en local)
# clé API Garmin dans ~/.config/garmin/connect-personal-api-key
make refresh                                     # collecte, calculs, contrôles, publication
make report                                      # régénère ce README et les fiches
make test                                        # tests unitaires
```

## Limites

{{limits}}

## Confidentialité

Aucune position GPS, aucun nom d'activité, aucune donnée brute et aucune valeur physiologique personnelle (cardio de repos, cardio max) dans le dépôt. Seuls des résultats agrégés sont publiés, et le dépôt n'est mis à jour que manuellement, pour ne pas révéler mes horaires de course.
