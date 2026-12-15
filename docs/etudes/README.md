# Études

Chaque étude suit le même format : une question, les données utilisées, la méthode, puis un critère de réussite. Le critère est écrit et commité **avant** le premier calcul (10/12/2026). Il ne change plus ensuite. Si un résultat ne remplit pas son critère, il est publié comme tel.

La section « Résultat » de chaque fiche est générée par `make report` à partir des données du jour.

| # | Étude | Question | Période |
|---|---|---|---|
| 1 | [Forme](01_forme.md) | Ma forme progresse-t-elle, à conditions égales ? | Septembre 2025 à aujourd'hui |
| 2 | [Prévisions](02_previsions.md) | Quel temps puis-je courir sur 5 km, 10 km, semi et marathon ? | Septembre 2025 à aujourd'hui |
| 2b | [Prévisions corrigées](02b_previsions_corrigees.md) | La méthode corrigée bat-elle les règles simples, sur des efforts futurs ? | À partir du 14/12/2026 |
| 3 | [Endurance](03_endurance.md) | Qu'est-ce qui me limite sur les longues distances ? | Septembre 2025 à aujourd'hui |
| 4 | [Charge et récupération](04_charge_recuperation.md) | Le repos et la fatigue changent-ils mes performances ? | Septembre 2025 à aujourd'hui |
| 5 | [Foulée et chaussures](05_foulee_chaussures.md) | Ma foulée se dégrade-t-elle, et mes chaussures changent-elles quelque chose ? | Août 2026 à aujourd'hui (montre Garmin) |

## Règles communes

- **Sources** : 142 sorties au 09/12/2026. Strava (septembre 2025 à août 2026, Apple Watch SE 3 via l'application Strava, cardio à partir de novembre 2025) et Garmin Forerunner 165 (depuis le 13/08/2026). La montre n'est portée que pendant les sorties : aucune donnée de journée ni de nuit.
- **Fréquence cardiaque** : sur les enregistrements de l'Apple Watch SE 3 via l'application Strava, le cardio n'arrive qu'environ un point sur cinq. La règle d'origine (prolongation de 10 s, seuil de 80 % par sortie) est remplacée par celle de l'[amendement](#amendement-du-10122026-appliqué-le-14122026-avant-tout-résultat) : interpolation sur 30 s maximum, seuil de 80 % par segment de 1 km.
- **Cardio de repos, cardio max et zones** : mesurés et stockés localement, jamais publiés. Les zones de Garmin ne sont plus utilisées, voir l'[amendement du 14/12/2026](#amendement-du-14122026-avant-tout-résultat-des-études-3-à-5).
- **Météo** : température, humidité et vent de l'air, pris dans les archives Open-Meteo à l'heure de départ. La position de départ est arrondie à 0,1° (environ 10 km), utilisée seulement pour la requête et jamais publiée. La température de la montre n'est pas utilisée, car la chaleur du corps la fausse.
- **Efforts appuyés** : un effort est appuyé s'il est à 5 % ou moins du record à date sur sa distance.
- **Incertitude** : chaque effet est donné avec un intervalle à 95 %, calculé par bootstrap par semaine (on tire des semaines entières au hasard, pour respecter la dépendance entre sorties proches).
- **Confidentialité** : aucune donnée brute ni série quotidienne n'est publiée. Seuls les résultats agrégés le sont.

## Amendement du 10/12/2026, appliqué le 14/12/2026 (avant tout résultat)

Au moment de cet amendement, aucun résultat des études 1 à 5 n'existait : ni code de modèle, ni table de résultats. Les seuls chiffres regardés sont les taux de couverture ci-dessous. **Aucun critère de réussite ne change.**

**Ce qui change**

| Sujet | Règle d'origine | Règle amendée |
|---|---|---|
| Trous de cardio | Dernière valeur prolongée de 10 s maximum | Interpolation linéaire sur les trous de 30 s ou moins. Les trous plus longs restent vides |
| Utilisable | Par sortie : 80 % des points | Par segment de 1 km : le cardio interpolé couvre au moins 80 % de la durée |
| Cardio d'un segment | Moyenne des points | Moyenne pondérée par le temps |
| Dérive cardiaque (étude 3) | Sortie utilisable | Même règle sur chaque moitié : les deux doivent atteindre 80 % |
| TRIMP (étude 4) | Somme sur la trace, sans correction des trous | Calculé sur la trace interpolée, puis multiplié par durée totale / durée couverte si la couverture est sous 100 %. Sous 50 %, estimé par la durée et l'allure, comme les sorties sans cardio. Les deux cas sont signalés dans `core.daily_load` |
| Pente manquante (étude 1) | Non précisé | Segment exclu de l'étude 1 |

**Durée** : c'est le temps enregistré. Une pause (aucun point pendant plus de 30 s) ne compte ni dans la durée totale, ni dans la durée couverte, car elle n'ajoute pas d'effort.

**Modèle d'estimation du TRIMP** : il est ajusté sur les sorties couvertes à 80 % ou plus, comme avant.

**Pourquoi** : sur le téléphone, le cardio est rare mais régulier. L'ancienne règle écartait des sorties entières à cause de quelques trous, y compris leurs bons kilomètres. Couverture mesurée le 14/12/2026 sur les 86 sorties au téléphone, dont 75 avec du cardio et 756 segments de 1 km :

| Mesure | Valeur |
|---|---|
| Écart entre deux mesures de cardio | médiane 1 s, 90e percentile 7 s, 99e percentile 11 s |
| Règle d'origine | 45 sorties utilisables, soit 492 segments |
| Règle amendée | 537 segments utilisables, répartis sur 74 sorties |
| Couverture par sortie, règle amendée | 49 sorties à 80 % ou plus, 23 entre 50 et 80 %, 3 sous 50 % |

**Limite** : la correction du TRIMP suppose que l'intensité est la même pendant les trous que pendant le reste de la sortie.

## Amendement du 14/12/2026 (avant tout résultat des études 3 à 5)

**Ce qui existait déjà** : les résultats des études 1 et 2, qui n'utilisent ni le cardio de repos, ni le cardio max, ni les zones. De l'étude 3, seule la valeur de l'exposant de fatigue avait été calculée, pour le contrôle de Riegel du marathon. Elle n'utilise pas le cardio. Aucun autre résultat des études 3 à 5 n'existait. **Aucun critère de réussite ne change.**

**Pourquoi** : le profil Garmin indique un cardio de repos de 160 bpm. C'est impossible : je ne porte la montre que pour courir, donc Garmin ne peut pas le mesurer. Avec cette valeur, le TRIMP compte comme nulle toute course sous 160 bpm. Les zones de Garmin sont inutilisables elles aussi : la zone 1 commence exactement à cette valeur, et les zones 1 à 3 ne font que 1 bpm de large.

**Ce qui change**

| Sujet | Règle d'origine | Règle amendée |
|---|---|---|
| Cardio de repos | Profil Garmin | Mesuré par moi-même, allongé, après 5 minutes |
| Cardio max | Profil Garmin | Plus haute valeur tenue au moins 30 s dans mes sorties, car elle dépasse celle du profil. Les pics isolés sont ignorés |
| Répartition de l'intensité (étude 3) | 5 zones Garmin regroupées en 3 blocs | Modèle à 3 zones de Seiler, en part du cardio max : facile sous 82 %, modéré de 82 à 87 %, dur au-dessus de 87 %. C'est le modèle d'où vient le repère 80/20 |
| Zones d'affichage | Zones Garmin | 5 zones à 50, 60, 70, 80 et 90 % du cardio max. Pour les graphiques seulement, jamais pour un résultat |
| Robustesse (étude 4) | Non prévue | Les résultats fondés sur le TRIMP sont aussi calculés avec un cardio de repos 10 bpm plus bas et 10 bpm plus haut. Le résultat dit si un verdict change |

**Confidentialité** : ces valeurs sont dans `config/athlete.csv`, un fichier local ignoré par Git. Elles ne figurent dans aucun résultat, graphique ou fiche. Le modèle de fichier est `config/athlete.example.csv`, avec des valeurs fictives.

## Précision du 15/12/2026 (pas un amendement)

Avant la montre Garmin, les fiches et les amendements appelaient la source du cardio « le téléphone ». Le cardio venait en fait d'une Apple Watch SE 3, reliée à l'application Strava, à partir de novembre 2025. Les sorties d'avant n'ont pas de cardio.

C'est une précision sur l'appareil. Aucune règle, aucun critère et aucun résultat ne change. Les amendements gardent leur texte d'origine. Dans les données, ces sorties gardent la valeur `phone` de la colonne `device`.
