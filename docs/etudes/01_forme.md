# Étude 1 : la forme

## Question

Est-ce que je cours plus vite pour le même effort cardiaque, une fois la pente, la chaleur et la fatigue en cours de sortie prises en compte ?

Un record ne bouge que les jours où je cours à fond. La forme, elle, se mesure à chaque sortie : c'est la vitesse que je tiens à une fréquence cardiaque donnée.

## Données

- Les sorties avec un cardio utilisable, découpées en segments de 1 km.
- On exclut les 10 premières minutes (le cardio met du temps à monter) et les segments avec un arrêt (vitesse moyenne sous 1,5 m/s).
- Pour chaque segment : vitesse, cardio moyen, pente moyenne, température de l'air, minutes écoulées depuis le départ.

## Méthode

Une régression linéaire sur tous les segments :

`log(vitesse) = cardio + pente + température + minutes écoulées + effet du mois`

L'**indice de forme** d'un mois est la vitesse prévue par le modèle dans des conditions fixes : 150 bpm, terrain plat, 15 °C, 20 minutes après le départ. Il est exprimé en allure (min/km), avec son intervalle à 95 %.

**Changement d'appareil** : le cardio vient de l'Apple Watch SE 3 via l'application Strava jusqu'au 11/08/2026, puis de la montre Garmin. On compare l'indice des 4 semaines avant et après le changement. Si l'écart dépasse deux fois l'écart habituel d'un mois à l'autre, le résultat le signale comme une rupture possible due au capteur.

**VO2 max Garmin** : présente sur 5 sorties seulement (depuis le 01/12/2026). Elle est affichée pour information, sans servir de mesure.

## Critères (fixés le 10/12/2026)

1. **L'indice mesure bien la forme** si, sur les mois avec au moins un effort appuyé, il est corrélé au meilleur VDOT du mois avec un coefficient de Spearman ≥ 0,5. Sinon, l'indice n'est pas utilisé dans l'étude 2.
2. **Je progresse** si l'indice des 3 derniers mois complets est plus rapide que celui des 3 premiers, avec un intervalle à 95 % qui ne contient pas zéro.

## Résultat

<!-- généré par make report -->

**Oui, je progresse : à effort cardiaque égal, je cours 15,4 % plus vite qu'au début.**

À 150 bpm sur terrain plat, mon allure est passée de **7:29 /km** (11/2025 à 01/2026) à **6:29 /km** (09/2026 à 11/2026). L'indice suit bien mes performances à fond, donc il peut servir à l'étude 2.

![Indice de forme par mois, en allure à 150 bpm](../img/etude1_indice.png)

| Mesure | Valeur [intervalle à 95 %] | Critère | Verdict | Détail |
|---|---|---|---|---|
| Corrélation entre l'indice et le meilleur VDOT du mois | 0,87 [0,45 ; 0,93] | Spearman >= 0,5 | validé | 12 mois avec un effort appuyé |
| Gain de vitesse, 3 derniers mois complets contre 3 premiers | 15,4 % [5,0 ; 25,0] | gain > 0, intervalle sans zéro | progression | 11/2025 à 01/2026 : 449 s/km, 09/2026 à 11/2026 : 389 s/km |
| Écart d'indice au passage de l'Apple Watch SE 3 à la montre Garmin | -8,1 % [-14,3 ; -0,2] | signalé si plus de 2 fois l'écart mensuel habituel | pas de rupture | écart mensuel habituel 4,4 %, 34 segments avant et 69 après |
| VO2 max Garmin, pour information | – | – | information | de 62 à 63 |

**À savoir**

- L'indice commence en 11/2025 : avant, aucun segment n'a un cardio utilisable.
- Au passage de l'Apple Watch SE 3 à la montre Garmin, en août 2026, l'indice change de -8,1 %. Verdict de la règle fixée : pas de rupture. Précision : écart mensuel habituel 4,4 %, 34 segments avant et 69 après. Une baisse joue contre la progression mesurée, elle ne peut pas l'expliquer.

*Données au 14/12/2026.*
