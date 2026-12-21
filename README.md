# Progression en course à pied : analyse de 16 mois de données

Une séance réussie ne dit pas si la forme progresse : un jour on court facile, un autre à fond, sous la chaleur ou en côte. Ce projet utilise 146 sorties (1 306 km, de septembre 2025 à décembre 2026) pour répondre à deux questions :

1. **La forme progresse-t-elle vraiment**, une fois les conditions rendues comparables ?
2. **Quel temps viser** du 5 km au marathon, une distance encore jamais courue ?

**[Voir le tableau de bord en ligne](https://public.tableau.com/app/profile/gabriel.daloiso/viz/Progressionrunning/PageRecords)** (Tableau Public)

![Progression des records par distance](docs/img/records.png)

## Résultats

**La forme progresse.** À 150 battements par minute, l'allure passe de 7:22 à 6:22 /km entre novembre 2025 et novembre 2026 (moyennes sur 3 mois). Les records suivent la même tendance :

| Distance | Au départ | Record actuel | Allure du record |
| --- | --- | --- | --- |
| 1 km | 4:53 (novembre 2025) | 3:29 (décembre 2026) | 3:29 /km |
| 5 km | 25:42 (novembre 2025) | 19:27 (décembre 2026) | 3:53 /km |
| 10 km | 54:37 (novembre 2025) | 39:24 (décembre 2026) | 3:56 /km |
| 15 km | 1:26:25 (janvier 2026) | 1:04:42 (décembre 2026) | 4:19 /km |
| Semi | 2:00:42 (janvier 2026) | 1:51:31 (mai 2026) | 5:17 /km |
| 30 km | 3:17:26 (janvier 2026) | 2:46:22 (novembre 2026) | 5:33 /km |

**Le marathon est estimé entre 3:52:30 et 3:58:50**, avec 3:55:40 comme scénario réaliste.

| Distance | Prudent | Réaliste | Optimiste | Record |
| --- | --- | --- | --- | --- |
| 5 km | 19:27 | 19:10 | 18:54 | 19:27 |
| 10 km | 42:06 | 40:33 | 39:24 | 39:24 |
| Semi | 1:54:33 | 1:51:31 | 1:32:53 | 1:51:31 |
| 30 km | 2:46:22 | 2:41:58 | 2:14:54 | 2:46:22 |
| Marathon | 3:58:50 | 3:55:40 | 3:52:30 | – |

Sur une distance déjà courue, le record fait partie du calcul. Il peut donc être plus rapide que le scénario réaliste : cette distance est alors un point fort par rapport aux autres.

## Choix d'analyse

**Comparer à effort égal.** L'allure moyenne d'un mois dépend surtout du type de sorties. L'analyse découpe donc chaque sortie en kilomètres, puis une régression linéaire isole l'effet du cardio, de la pente, de la température et de la durée. Elle donne l'allure tenue à 150 battements par minute, sur le plat et à 15 °C : les écarts d'un mois à l'autre reflètent alors surtout la forme.

**Estimer les temps avec la formule de Riegel.** C'est la référence des calculateurs de temps en course à pied. Elle part d'un record et l'ajuste à une autre distance, en tenant compte du ralentissement quand la course s'allonge : `T2 = T1 × (D2 / D1)^1,06`. Elle est appliquée aux records des distances proches, entre la moitié et le double de la distance visée.

**Donner une fourchette plutôt qu'un seul chiffre.** Chaque record proche donne sa propre estimation. La plus rapide est le scénario optimiste, la plus lente le prudent, la médiane le réaliste.

**Garder la méthode la plus simple.** Une première méthode déduisait les temps du cardio. Testée sur les efforts passés, elle se trompait en moyenne de 2 min 56 s sur 5 km, contre 38 s en reprenant simplement le record du moment. Elle n'a pas été retenue.

## Tableau de bord

**Records** : meilleur temps et progression par distance (image en haut de page).

**Estimations** : les trois scénarios, distance par distance, et leur évolution.

![Temps estimés par distance](docs/img/estimations.png)

**Forme** : allure à effort égal, cardio à allure fixe et répartition de l'intensité.

![Allure à effort égal, cardio et intensité par mois](docs/img/forme.png)

**Volume** : kilomètres par mois et totaux.

![Kilomètres par mois](docs/img/volume.png)

## Du poignet au tableau de bord

```
Montre Garmin ─> Python ─> DuckDB (SQL) ─> Contrôles ─> Google Sheets ─> Tableau Public
```

| Étape | Ce qui s'y passe |
|---|---|
| Collecte | Un script Python récupère chaque jour les nouvelles sorties sur Garmin Connect, et la météo de chacune |
| Préparation | Des requêtes SQL nettoient les données, retirent les doublons et fusionnent les sources |
| Analyse | Python découpe les sorties en kilomètres, puis calcule l'allure à effort égal, les records et les temps estimés |
| Contrôle | 120 contrôles vérifient les résultats. Si un seul échoue, rien n'est publié |
| Publication | Les tables mensuelles partent vers Google Sheets, la source du tableau de bord |

Le projet a commencé avec un export Strava. Il est passé à Garmin en août 2026, pour automatiser la collecte et obtenir un cardio plus précis. Les deux historiques sont fusionnés.

## Limites

- Les données viennent d'un seul coureur : les résultats ne se généralisent pas.
- L'estimation du marathon ne pourra être vérifiée que le jour où il sera couru.
- Le cardio à allure fixe varie beaucoup d'un mois à l'autre et ne montre pas de tendance nette.

## Le dépôt

| Dossier | Contenu |
|---|---|
| `src/running/` | Collecte, analyse et publication (Python) |
| `sql/` | Préparation des données |
| `checks/`, `tests/` | 120 contrôles des données. 89 tests du code, relancés à chaque envoi sur GitHub |
| `docs/` | Images et [dictionnaire des données](docs/data_dictionary.md) |

`make refresh` lance toute la chaîne. Les données personnelles (tracés GPS, dates des sorties, seuils cardiaques) restent en local : seules des tables mensuelles sont publiées.
