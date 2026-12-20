# Étude 4 : la charge et la récupération

## Question

Est-ce que la fatigue accumulée et les jours de repos changent mes performances ?

## Mesurer la charge

Garmin ne fournit pas de charge d'entraînement. Je la calcule pour chaque sortie avec le **TRIMP de Banister** : la durée multipliée par l'intensité cardiaque, avec un poids qui grandit vite quand le cardio monte.

`TRIMP = minutes × r × 0,64 × e^(1,92 × r)`, avec `r = (cardio − cardio repos) / (cardio max − cardio repos)`

- Il est calculé seconde par seconde sur la trace, avec le cardio interpolé sur les trous de 30 s ou moins.
- Si le cardio couvre moins de 100 % de la durée, le TRIMP est multiplié par durée totale / durée couverte, et la sortie est signalée.
- Pour les 11 sorties sans cardio, et pour celles couvertes à moins de 50 %, il est estimé à partir de la durée et de l'allure (modèle ajusté sur les sorties couvertes à 80 % ou plus), et ces sorties sont signalées.
- Ces règles viennent de l'[amendement](README.md#amendement-du-10122026-appliqué-le-14122026-avant-tout-résultat), écrit avant tout résultat.
- Le cardio de repos et le cardio max sont mesurés, et non lus dans le profil Garmin. Les résultats sont aussi calculés avec un cardio de repos 10 bpm plus bas et 10 bpm plus haut, voir l'[amendement du 14/12/2026](README.md#amendement-du-14122026-avant-tout-résultat-des-études-3-à-5).

À partir de la charge quotidienne, on calcule :
- la **forme de fond** (CTL), moyenne de la charge sur environ 42 jours ;
- la **fatigue** (ATL), moyenne sur environ 7 jours ;
- la **fraîcheur** (TSB = CTL − ATL) ;
- le **rapport aigu sur chronique** : charge des 7 derniers jours divisée par la moyenne hebdomadaire des 28 derniers.

C'est le modèle forme et fatigue de Banister, utilisé par TrainingPeaks.

## Mesurer la qualité d'une sortie

La **qualité** d'une sortie, c'est l'écart entre la vitesse réelle et celle que prévoit le modèle de l'étude 1 au même cardio, sur la même pente et à la même température. Un écart positif veut dire « plus rapide que prévu pour le même effort ». Ça fonctionne sur toutes les sorties, pas seulement les sorties à fond.

**Mesure secondaire** : l'effort ressenti (RPE) et la sensation notés dans Garmin, depuis août 2026.

## Méthode

On estime l'effet de la fraîcheur (TSB), des jours de repos (1, 2, 3 ou plus) et du rapport aigu sur chronique sur la qualité. On utilise une régression robuste, avec un intervalle à 95 % par bootstrap par semaine. Les 42 premiers jours sont exclus, le temps que la forme de fond se stabilise.

## Critères (fixés le 10/12/2026)

1. Un facteur a **un effet** si son intervalle à 95 % ne contient pas zéro **et** si l'effet atteint au moins 1 % de vitesse (environ 3 s/km), pour une variation réaliste du facteur. Par exemple : 1 jour de repos contre 3, ou une fraîcheur au 1er quartile contre le 3e.
2. Sinon, le résultat est **« pas d'effet mesurable avec mes données »**, avec le plus petit effet que les données auraient pu détecter.

## Limite assumée

C'est une étude d'observation : je me repose souvent avant les sorties dures, donc les jours de repos et l'intensité prévue se mélangent. Le résultat dit « va avec », pas « cause ».

## Résultat

<!-- généré par make report -->

**La fraîcheur va avec une vitesse plus basse de 4,9 % au même cardio ; aucun effet mesurable pour les jours de repos et le rapport aigu sur chronique.**

![Effet de chaque facteur sur la vitesse au même cardio](../img/etude4_effets.png)

| Mesure | Valeur [intervalle à 95 %] | Critère | Verdict | Détail |
|---|---|---|---|---|
| Fraîcheur (TSB), du 1er au 3e quartile | -4,9 % de vitesse [-7,2 ; -2,1] | intervalle sans zéro et effet d'au moins 1 % | effet | plus petit effet détectable 3,7 %. Cardio de repos 10 bpm plus bas : -4,8 %, plus haut : -4,8 %, verdict inchangé |
| 3 jours de repos ou plus, contre 1 | -1,1 % de vitesse [-4,6 ; 2,5] | intervalle sans zéro et effet d'au moins 1 % | pas d'effet mesurable avec mes données | plus petit effet détectable 5,0 %. Cardio de repos 10 bpm plus bas : -1,1 %, plus haut : -1,2 %, verdict inchangé. Sorties par jours de repos : 0 j : 26, 1 j : 59, 2 j : 15, 3+ j : 32 |
| Rapport aigu sur chronique, du 1er au 3e quartile | -0,8 % de vitesse [-1,8 ; 0,5] | intervalle sans zéro et effet d'au moins 1 % | pas d'effet mesurable avec mes données | plus petit effet détectable 1,7 %. Cardio de repos 10 bpm plus bas : -0,8 %, plus haut : -0,8 %, verdict inchangé |

### Complément : exploratoire, après coup

Même régression, avec la forme de fond (CTL) et la fatigue (ATL) séparées au lieu de leur différence.

| Mesure | Valeur [intervalle à 95 %] | Critère | Verdict | Détail |
|---|---|---|---|---|
| Forme de fond (CTL) seule, du 1er au 3e quartile | -2,5 % de vitesse [-4,9 ; -0,1] | aucun | exploratoire, après coup | Cardio de repos 10 bpm plus bas : -2,6 %, plus haut : -2,5 %. Corrélation entre CTL et ATL : 0,70 |
| Fatigue (ATL) seule, du 1er au 3e quartile | 6,0 % de vitesse [3,1 ; 8,6] | aucun | exploratoire, après coup | Cardio de repos 10 bpm plus bas : 6,0 %, plus haut : 5,9 %. Corrélation entre CTL et ATL : 0,70 |

C'est surtout la fatigue récente qui compte, et dans un sens inattendu : après une semaine chargée, je cours plus vite au même cardio. Une explication possible est que la fatigue freine le cardio, ce qui gonfle la qualité mesurée. Mes données ne permettent pas de trancher.

**Mesure secondaire** (descriptive)

| Mesure | Valeur [intervalle à 95 %] | Critère | Verdict | Détail |
|---|---|---|---|---|
| Effort ressenti, corrélation avec la fraîcheur | -0,03 | aucun | descriptif | corrélation avec la qualité -0,21 |
| Sensation, corrélation avec la fraîcheur | -0,23 | aucun | descriptif | corrélation avec la qualité 0,51 |

**À savoir** : c'est une étude d'observation. Le résultat dit « va avec », pas « cause ».

*Données au 19/12/2026.*
