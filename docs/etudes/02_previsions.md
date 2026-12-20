# Étude 2 : les prévisions

## Question

Quel temps puis-je courir sur 5 km, 10 km et semi dans 1 à 3 mois, et sur un marathon ?

## Ce qui change par rapport à la v1

La v1 prévoyait le **record**. Or un record ne bouge que si je cours la distance à fond, donc la règle « le record ne bouge pas » était presque impossible à battre. La v2 prévoit ma **performance à fond** et la compare à tous mes efforts appuyés, pas seulement aux records.

## Données

- L'indice de forme mensuel (étude 1).
- Les efforts appuyés : 28 sur 5 km, 20 sur 10 km, 6 sur semi au 09/12/2026, une fois exclues les traces dont la distance est recalculée (haversine).

## Méthode

1. L'indice de forme est projeté sur 3 mois avec la courbe à plateau de la v1 (une progression qui ralentit vers un plafond).
2. Une droite relie l'indice de forme au VDOT des efforts appuyés du même mois. Elle est ajustée sur le passé seulement.
3. Le VDOT prévu est converti en temps par distance, avec le facteur de calibration de la v1 (écart entre vitesse et endurance).

## Validation

Je rejoue le passé. À la fin de chaque mois (à partir de 6 mois d'historique), tout est recalculé avec les données connues à cette date. Puis la prévision est comparée à **chaque effort appuyé** des 1 à 3 mois suivants.

Deux règles simples servent de référence :
- **R1** : le record à date (la référence de la v1) ;
- **R2** : le temps de mon dernier effort appuyé sur la distance.

## Critères (fixés le 10/12/2026)

1. Une distance est **validée** si l'erreur moyenne (MAE) de la méthode est plus basse que celle de R1 **et** de R2, avec au moins 8 efforts appuyés dans le test.
2. Une distance avec moins de 8 efforts dans le test est déclarée **« données insuffisantes »**. Ce n'est pas un échec : c'est un constat. Au 09/12/2026, c'est le cas attendu pour le semi (6 efforts appuyés).
3. Pour une distance non validée, le tableau de bord affiche une **estimation du jour** (« si je courais à fond aujourd'hui »), avec la marge d'erreur du 10 km, et non une prévision.

## Marathon

Il n'y a pas de marathon dans mes données, donc on ne peut pas valider de prévision. Les trois scénarios de la v1 sont conservés et recalculés chaque jour :
- **optimiste** : équivalence VDOT ;
- **réaliste** : médiane des variantes de Vickers et Vertosick ;
- **prudent** : variante la plus lente.

Le contrôle par la formule de Riegel utilise désormais mon **exposant personnel** (étude 3), en plus de 1,06.

## Résultat

<!-- généré par make report -->

**Je ne sais pas encore prévoir mes temps : la méthode fait moins bien qu'une règle simple sur le 5 km et le 10 km, et les données manquent pour conclure sur le semi.**

![Erreur moyenne de la méthode et des deux règles simples, par distance](../img/etude2_erreurs.png)

| Mesure | Valeur [intervalle à 95 %] | Critère | Verdict | Détail |
|---|---|---|---|---|
| Erreur moyenne sur 5 km | 176,1 s [142,1 ; 212,0] | MAE sous R1 et R2, avec au moins 8 efforts | non validé | R1 37,8 s (écart 110,8 à 168,0), R2 37,3 s (écart 110,8 à 167,9), 42 tests, biais moyen 176,1 s |
| Erreur moyenne sur 10 km | 376,0 s [327,3 ; 422,9] | MAE sous R1 et R2, avec au moins 8 efforts | non validé | R1 176,7 s (écart 161,7 à 242,2), R2 191,0 s (écart 144,9 à 233,0), 32 tests, biais moyen 376,0 s |
| Erreur moyenne sur semi | 411,2 s [108,4 ; 941,5] | MAE sous R1 et R2, avec au moins 8 efforts | données insuffisantes | R1 171,7 s (écart -2,6 à 431,1), R2 163,6 s (écart 68,1 à 431,1), 7 tests, biais moyen 390,6 s |

R1 est le record à date, R2 le dernier effort appuyé. L'écart est l'erreur de la méthode moins celle de la règle : positif, la méthode fait moins bien.

**Si je courais à fond aujourd'hui**

Une distance non validée n'a pas de prévision, seulement une estimation du jour, avec la marge d'erreur du 10 km appliquée en pourcentage. Le dernier effort appuyé est donné avec l'erreur de la règle R2 : c'est la meilleure règle sur le passé, et le chiffre principal de Power BI.

| Distance | Type | Mois | Temps | Marge |
|---|---|---|---|---|
| 5 km | estimation du jour | 12/2026 | 19:19 | ± 2:46 |
| 5 km | dernier effort appuyé | 12/2026 | 20:01 | ± 0:37 |
| 10 km | estimation du jour | 12/2026 | 41:00 | ± 5:53 |
| 10 km | dernier effort appuyé | 12/2026 | 39:24 | ± 3:11 |
| semi | estimation du jour | 12/2026 | 1:43:25 | ± 14:51 |
| semi | dernier effort appuyé | 12/2026 | 1:53:22 | ± 2:44 |

**Marathon** (aucune validation possible, je n'en ai pas couru) : 3:14:00 (optimiste), 3:48:48 (réaliste), 4:18:06 (prudent). Contrôle de Riegel avec mon exposant personnel : 4:00:26.

**À savoir** : la méthode a un défaut, décrit et corrigé dans l'[étude 2b](02b_previsions_corrigees.md). Le résultat ci-dessus reste celui de la méthode fixée au départ.

*Données au 19/12/2026.*
