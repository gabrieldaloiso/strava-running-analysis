# Étude 3 : l'endurance

## Question

Qu'est-ce qui me limite sur les longues distances ? Et ma façon de m'entraîner aide-t-elle à progresser ?

## Méthode

**1. Mon exposant de fatigue personnel.** La formule de Riegel suppose que le temps augmente avec la distance selon un exposant de 1,06. On ajuste mon propre exposant sur mes efforts appuyés, du 1 km au 30 km : `log(temps) = a + k × log(distance)`. Plus k est grand, plus je ralentis quand la distance augmente.

**2. La dérive cardiaque.** Elle se mesure sur les sorties de 60 minutes ou plus courues à allure régulière (variation de vitesse sous 15 %, 10 premières minutes exclues). On compare la vitesse par battement de cœur entre la première et la seconde moitié. Une dérive inférieure à 5 % est le repère classique d'une bonne endurance de base (Friel).

**3. La répartition de l'intensité.** On calcule, par mois, le temps passé dans les trois zones du modèle de Seiler, en part du cardio max : facile (sous 82 %), modéré (de 82 à 87 %), dur (au-dessus de 87 %). La référence est le modèle « 80/20 » observé chez les coureurs d'endurance, qui utilise ces trois zones : environ 80 % du temps en facile. Les zones Garmin ne sont pas utilisées, voir l'[amendement du 14/12/2026](README.md#amendement-du-14122026-avant-tout-résultat-des-études-3-à-5).

## Critères (fixés le 10/12/2026)

1. **L'endurance est mon facteur limitant** si au moins l'une de ces deux conditions est remplie :
   - la borne basse de l'intervalle à 95 % de mon exposant k est au-dessus de 1,06 ;
   - la dérive médiane de mes sorties longues des 3 derniers mois dépasse 5 %.
2. **Mon endurance progresse** si la dérive baisse dans le temps (pente négative, intervalle à 95 % sans zéro).
3. La répartition de l'intensité est **descriptive**, sans critère. Elle est comparée au repère 80/20 et sert de piste d'action.

## Résultat

<!-- généré par make report -->

**Mes données ne démontrent pas que l'endurance est mon facteur limitant, ni qu'elle progresse.**

La piste d'action est ailleurs : je passe **31 % de mon temps en facile**, contre environ 80 % dans le modèle de référence.

![Part du temps en facile, modéré et intense, par mois](../img/etude3_intensite.png)

| Mesure | Valeur [intervalle à 95 %] | Critère | Verdict | Détail |
|---|---|---|---|---|
| Exposant de fatigue personnel | 1,08 [1,04 ; 1,11] | borne basse > 1,06 | condition non remplie | 91 efforts appuyés sur 57 sorties |
| Dérive médiane des sorties longues, 3 derniers mois | 4,3 % [0,5 ; 8,5] | médiane > 5 % | condition non remplie | 5 sorties longues et régulières |
| L'endurance est mon facteur limitant | – | au moins une des deux conditions | non démontré | aucune condition remplie |
| Évolution de la dérive | 0,02 points par mois [-0,29 ; 0,32] | pente négative, intervalle sans zéro | progression non démontrée | 16 sorties sur 23 longues, dont 11 avec l'Apple Watch SE 3 |
| Part du temps en facile | 31,1 % [24,8 ; 37,7] | aucun, repère 80 % | descriptif | modéré 36,2 %, intense 32,7 %. 3 derniers mois : 41,3 / 27,3 / 31,3 % |

**À savoir** : la dérive récente repose sur 5 sorties seulement. La répartition de l'intensité est descriptive, sans critère.

*Données au 19/12/2026.*
