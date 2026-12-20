# Étude 5 : la foulée et les chaussures (exploratoire)

## Question

Ma foulée se dégrade-t-elle en fin de sortie longue ? Mes chaussures changent-elles mon efficacité ?

## Données

Les sorties enregistrées par la Garmin Forerunner 165 depuis le 13/08/2026 :
- cadence ;
- longueur de pas ;
- temps de contact au sol ;
- oscillation verticale et ratio vertical ;
- puissance.

Ces mesures viennent du poignet. Il n'y a pas de capteur de poitrine.

## Méthode

1. **Dégradation de la foulée** : sur les sorties de 60 minutes ou plus, on compare chaque mesure entre le premier et le dernier quart de la sortie, à vitesse comparable.
2. **Chaussures** : on compare la qualité d'une sortie (définie dans l'étude 4) selon la paire portée, à distance et intensité comparables. Les chaussures viennent de Strava et de `config/gear_overrides.csv`.

## Statut

L'étude est **exploratoire** : environ 4 mois de données et un seul appareil. Les résultats sont décrits avec leur intervalle à 95 %, mais aucune conclusion n'est revendiquée. Il n'y a donc pas de critère de réussite.

## Résultat

<!-- généré par make report -->

**Piste à confirmer, sans conclusion : en fin de sortie longue, ma foulée change (en hausse : cadence ; en baisse : longueur de pas, temps de contact au sol et oscillation verticale), et aucune paire de chaussures ne se détache nettement.**

![Changement de la foulée entre le premier et le dernier quart des sorties longues](../img/etude5_foulee.png)

| Mesure | Valeur [intervalle à 95 %] | Critère | Verdict | Détail |
|---|---|---|---|---|
| Cadence, dernier quart contre premier | 1,5 % [0,9 ; 1,9] | aucun | exploratoire | 5 sorties longues, à vitesse égale. Intervalle fragile : 5 semaines seulement |
| Longueur de pas, dernier quart contre premier | -2,2 % [-2,9 ; -1,5] | aucun | exploratoire | 5 sorties longues, à vitesse égale. Intervalle fragile : 5 semaines seulement |
| Temps de contact au sol, dernier quart contre premier | -1,5 % [-2,5 ; -0,7] | aucun | exploratoire | 5 sorties longues, à vitesse égale. Intervalle fragile : 5 semaines seulement |
| Oscillation verticale, dernier quart contre premier | -3,0 % [-5,0 ; -1,5] | aucun | exploratoire | 5 sorties longues, à vitesse égale. Intervalle fragile : 5 semaines seulement |
| Ratio vertical, dernier quart contre premier | -0,8 % [-2,2 ; 0,3] | aucun | exploratoire | 5 sorties longues, à vitesse égale. Intervalle fragile : 5 semaines seulement |
| Puissance, dernier quart contre premier | -0,8 % [-4,5 ; 3,8] | aucun | exploratoire | 5 sorties longues, à vitesse égale. Intervalle fragile : 5 semaines seulement |
| Qualité avec Adidas EVO SL, contre ASICS Novablast 6 | 5,5 % de vitesse [-1,2 ; 12,1] | aucun | exploratoire | ASICS Novablast 6 : 47 sorties, 7,0 km en médiane ; Adidas EVO SL : 13 sorties, 6,8 km en médiane |

**À savoir** : la foulée repose sur 5 sorties longues. Les intervalles sont donc fragiles.

*Données au 19/12/2026.*
