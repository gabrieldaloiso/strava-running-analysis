# Ce que mes données de course disent de ma progression

Je cours depuis septembre 2025. Ce projet répond à quatre questions avec mes propres données : 144 sorties, 1 284 km, de septembre 2025 à décembre 2026.

1. **Est-ce que je progresse vraiment**, à effort égal ?
2. **Qu'est-ce qui me limite**, et ma façon de m'entraîner est-elle la bonne ?
3. **La fatigue et le repos** changent-ils mes performances ?
4. **Quel temps puis-je viser** sur 5 km, 10 km, semi et marathon ?

Chaque question est une étude dont le critère de réussite a été écrit et commité **avant** le premier calcul (9a3eacd, le 10/12/2026). Un résultat qui ne remplit pas son critère est publié comme tel.

*Chiffres générés automatiquement le 15/12/2026.*

## En bref

**Je progresse, et c'est mesuré.** À 150 bpm, je suis passé de 7:29 à 6:29 /km (moyennes sur 3 mois) entre novembre 2025 et novembre 2026, soit 15,4 % de vitesse pour le même effort cardiaque (intervalle à 95 % : [5,0 ; 25,0]).

**Je cours trop souvent trop vite.** Sur toute la période, 29,9 % de mon temps est en intensité facile, 36,8 % en modéré et 33,3 % en dur, contre environ 80 % en facile chez les coureurs d'endurance.

**L'endurance n'est pas un point faible démontré.** Mon exposant de fatigue est de 1,08 [1,04 ; 1,11], pas significativement au-dessus de la norme de 1,06, et la dérive cardiaque de mes sorties longues récentes est de 4,2 % (repère : 5 %).

**Être reposé ne me rend pas plus rapide**, au contraire : à cardio égal, je cours 5,1 % moins vite quand je suis frais (intervalle [-7,4 ; -2,3]). C'est un lien, pas une cause. L'analyse complémentaire, faite après coup, montre que l'effet vient surtout de la fatigue récente. Une explication possible : la fatigue fait baisser le cardio, ce qui donne l'impression de courir plus vite au même cardio. Mes données ne permettent pas de trancher. Les jours de repos et les pics de charge n'ont pas d'effet mesurable sur mes sorties.

**Mes prévisions n'ont pas passé leur test.** En rejouant le passé, la méthode enregistrée se trompait de 2:56 sur 5 km et 6:16 sur 10 km, plus que la règle simple « mon dernier effort à fond » (0:37 et 3:11). Une version corrigée est suivie en direct depuis le 14/12/2026 : 0 effort sur les 8 nécessaires pour la juger.

**Premier marathon : autour de 3:48:48**, entre 3:14:00 et 4:18:06 selon les hypothèses. C'est une extrapolation : je n'ai jamais couru plus de 30,1 km.

## Mes records

| Distance | Temps | Allure | Date |
|---|---|---|---|
| 5 km | 19:27 | 3:53 /km | 07/12/2026 |
| 10 km | 39:24 | 3:56 /km | 07/12/2026 |
| 15 km | 1:04:42 | 4:19 /km | 09/12/2026 |
| semi | 1:51:31 | 5:17 /km | 15/05/2026 |
| 30 km | 2:46:22 | 5:33 /km | 03/11/2026 |

## Comment je mesure ma forme

Un record ne bouge que les jours où je cours à fond. Ma forme, elle, se mesure à **chaque sortie** : c'est la vitesse que je tiens à une fréquence cardiaque donnée. Un modèle statistique compare chaque kilomètre couru dans les mêmes conditions (150 bpm, terrain plat, 15 °C, 20 minutes après le départ). La chaleur vient des archives météo, la pente de la trace GPS.

![Indice de forme par mois, en allure à 150 bpm](docs/img/etude1_indice.png)

*Allure à 150 bpm, sur plat et à 15 °C, mois par mois. La bande est l'intervalle à 95 %. Plus haut : plus rapide.*

## Résultats des études

| Étude | Question | Verdict |
|---|---|---|
| 1. [Forme](docs/etudes/01_forme.md) | Ma forme progresse-t-elle, à conditions égales ? | Progression validée, +15,4 % |
| 2. [Prévisions](docs/etudes/02_previsions.md) | Quel temps puis-je courir sur 5 km, 10 km, semi et marathon ? | Non validé sur 5 km et 10 km ; données insuffisantes sur semi |
| 2b. [Prévisions corrigées](docs/etudes/02b_previsions_corrigees.md) | La méthode corrigée bat-elle les règles simples, sur des efforts futurs ? | En cours, 0 effort sur 8 sur les 3 distances |
| 3. [Endurance](docs/etudes/03_endurance.md) | Qu'est-ce qui me limite sur les longues distances ? | Endurance non démontrée comme limite, 29,9 % du temps en facile |
| 4. [Charge et récupération](docs/etudes/04_charge_recuperation.md) | Le repos et la fatigue changent-ils mes performances ? | Effet : fraîcheur -5,1 % de vitesse ; rien de mesurable pour repos et pics de charge |
| 5. [Foulée et chaussures](docs/etudes/05_foulee_chaussures.md) | Ma foulée se dégrade-t-elle, et mes chaussures changent-elles quelque chose ? | Exploratoire, 4 sorties longues |

Le détail de chaque étude (question, méthode, critère, résultat) est dans [docs/etudes/](docs/etudes/).

## Ce que j'en fais

**Plus de footing facile.** Je passe à trois séances par semaine (fractionné, footing facile, sortie longue). L'objectif est de faire remonter la part d'intensité facile, et ce projet mesurera si ça marche.

**Courir à fond plus souvent sur 10 km et semi.** Avec seulement 6 efforts appuyés sur semi, aucune prévision ne peut y être validée.

## Architecture

```mermaid
flowchart LR
    S["Export Strava"] --> R["raw"]
    G["API Garmin"] --> R
    W["Archives météo"] --> R
    R --> ST["staging"] --> C["core"] --> M["marts"]
    M <--> P["Modèles Python"]
    M --> K{"85 contrôles"}
    K --> PB["Power BI"]
    K --> RE["README et fiches"]
```

1. **Collecte** chaque matin : sorties Garmin (cardio seconde par seconde, cadence, foulée, puissance), historique Strava, météo.
2. **Transformations en SQL** dans DuckDB, en trois couches : données nettoyées, tables métier (sorties, kilomètres, efforts, charge quotidienne), tables d'analyse.
3. **Modèles en Python** : indice de forme, charge d'entraînement (TRIMP de Banister), dérive cardiaque, prévisions validées en rejouant le passé.
4. **85 contrôles automatiques** : si un seul échoue, rien n'est publié.
5. **Publication** vers Power BI, et ce README régénéré par `make report`.

Détail : [docs/architecture.md](docs/architecture.md).

## Rigueur

- **Pré-enregistrement** : les critères sont commités avant les résultats, et les amendements sont datés et faits avant tout résultat de l'étude concernée ([docs/etudes/README.md](docs/etudes/README.md)).
- **Prévisions suivies dans le temps** : chaque jour, les prévisions sont ajoutées à un journal qu'on ne réécrit jamais ([docs/forecast_log.csv](docs/forecast_log.csv)). Elles seront jugées sur mes futurs efforts.
- **74 tests unitaires** sur données synthétiques, lancés par GitHub Actions à chaque envoi.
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

- Les efforts sont mesurés à l'entraînement et non en compétition, pauses comprises.
- Le cardio vient d'une Apple Watch SE 3 à partir de novembre 2025, puis d'une montre Garmin à partir d'août 2026, deux capteurs au poignet. Les premières sorties, avant la montre, n'ont pas de cardio. Au changement de montre, l'indice de forme baisse de 8,1 % [0,2 ; 14,3] : cette baisse va contre la progression mesurée, elle ne l'explique donc pas.
- 11 sorties n'ont pas de cardio : leur charge est estimée par la durée et l'allure.
- Ce sont des études d'observation : un lien n'est pas une cause.
- Certains échantillons sont petits : 4 sorties longues pour la dérive récente, 4 pour la foulée, 3 efforts appuyés testés sur semi.

## Confidentialité

Aucune position GPS, aucun nom d'activité, aucune donnée brute et aucune valeur physiologique personnelle (cardio de repos, cardio max) dans le dépôt. Seuls des résultats agrégés sont publiés, et le dépôt n'est mis à jour que manuellement, pour ne pas révéler mes horaires de course.
