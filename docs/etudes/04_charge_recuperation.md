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
