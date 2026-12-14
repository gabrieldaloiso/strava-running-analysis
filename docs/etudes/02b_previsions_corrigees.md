# Étude 2b : les prévisions, corrigées

## Pourquoi cette étude

L'[étude 2](02_previsions.md) n'a pas rempli son critère : sur 5 km et 10 km, toutes ses prévisions étaient trop lentes. Sa méthode contient un défaut, trouvé en lisant ses résultats :

- la droite relie l'indice de forme au VDOT de **tous** les efforts appuyés du mois, donc à leur niveau **moyen**, sorties longues comprises ;
- le facteur de calibration de la v1 est calculé par rapport au **meilleur** VDOT du mois.

La prévision part donc d'un niveau moyen, puis lui applique une correction prévue pour le meilleur niveau. Les deux décalages s'ajoutent.

L'étude 2 garde son résultat. Cette étude est nouvelle, avec son propre verdict.

## La correction

Une seule chose change : la droite relie l'indice de forme au **meilleur VDOT des efforts appuyés de chaque mois**, soit un point par mois. Elle parle ainsi du même niveau que le facteur de calibration.

Tout le reste est identique à l'étude 2 : indice de forme, courbe à plateau, facteur de calibration, distances, règles R1 et R2.

## Deux lectures séparées

**1. Sur le passé : exploratoire, après coup.** La méthode corrigée est rejouée sur les mêmes données que l'étude 2. Comme la correction a été trouvée en regardant ces données, ce résultat **ne peut rien valider**. Il est donné pour information.

**2. Sur l'avenir : le verdict officiel.** Chaque jour, le pipeline enregistre ses prévisions à 1, 2 et 3 mois dans un journal (`marts.forecast_log`), avec les valeurs de R1 et de R2 ce jour-là. Une ligne écrite n'est jamais modifiée ni supprimée, et un contrôle le vérifie à chaque mise à jour.

- Comme dans l'étude 2, une prévision est faite à la fin d'un mois et comparée aux efforts appuyés des 1 à 3 mois suivants. La prévision retenue pour un mois est la dernière enregistrée ce mois-là.
- Seuls comptent les efforts appuyés datés **après le jour du commit de cette fiche** (14/12/2026).
- Les premiers efforts testés seront donc ceux de janvier 2027.

## Critère (fixé le 14/12/2026, identique à l'étude 2)

1. Une distance est **validée** si l'erreur moyenne (MAE) de la méthode est plus basse que celle de R1 **et** de R2, avec au moins 8 efforts appuyés dans le test prospectif.
2. Tant qu'une distance a moins de 8 efforts, son statut est **« en cours, n efforts sur 8 »**.
3. À partir de 8 efforts, le verdict est calculé, puis mis à jour avec les efforts suivants. Le nombre d'efforts est toujours affiché.

Si la méthode change, une nouvelle fiche est écrite et le compteur repart de zéro.

## Résultat

<!-- généré par make report -->
