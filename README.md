# Analyse de course à pied (Strava et Garmin)

Projet de data analyse sur 16 mois de course à pied : collecte automatique des données de la montre, contrôle qualité, tables mensuelles et tableau de bord public mis à jour chaque jour.

**[Live dashboard](https://public.tableau.com/app/profile/gabriel.daloiso/viz/Progressionencoursepied/PageRecords)** (Tableau Public)

### Records

![Page Records du tableau de bord](docs/img/records.png)

### Estimations

![Page Estimations du tableau de bord](docs/img/estimations.png)

### Forme

![Page Forme du tableau de bord](docs/img/forme.png)

### Volume

![Page Volume du tableau de bord](docs/img/volume.png)

## Chiffres clés

1 306 km sur 146 sorties, de septembre 2025 à décembre 2026.

**Records**

| Distance | Temps | Mois | Allure /km |
| --- | --- | --- | --- |
| 1 km | 3:29 | décembre 2026 | 3:29 |
| 5 km | 19:27 | décembre 2026 | 3:53 |
| 10 km | 39:24 | décembre 2026 | 3:56 |
| 15 km | 1:04:42 | décembre 2026 | 4:19 |
| Semi | 1:51:31 | mai 2026 | 5:17 |
| 30 km | 2:46:22 | novembre 2026 | 5:33 |

**Temps estimés** (calculés à partir des records, voir « Méthodes »)

| Distance | Prudent | Réaliste | Optimiste | Record |
| --- | --- | --- | --- | --- |
| 5 km | 19:27 | 19:10 | 18:54 | 19:27 |
| 10 km | 42:06 | 40:33 | 39:24 | 39:24 |
| Semi | 1:54:33 | 1:51:31 | 1:32:53 | 1:51:31 |
| 30 km | 2:46:22 | 2:41:58 | 2:14:54 | 2:46:22 |
| Marathon | 3:58:50 | 3:55:40 | 3:52:30 | – |

**Cardio** : à 150 bpm, l'allure estimée est passée de 7:22 à 6:22 /km entre novembre 2025 et novembre 2026 (moyennes sur 3 mois).

## Le tableau de bord

| Page | Ce qu'elle montre |
|---|---|
| Course à pied | Les chiffres clés en un coup d'œil |
| Volume | Kilomètres et plus longue sortie, par mois |
| Intensité | Part du temps passé en facile, modéré et intense, par mois |
| Cardio | Allure à 150 bpm et cardio moyen à allure fixe, par mois |
| Records | Progression des records et tableau des meilleurs temps |
| Estimations | Temps prudent, réaliste et optimiste pour 5 km, 10 km, semi, 30 km et marathon |

## Fonctionnement

```
Garmin Connect (API)   ─┐
                        ├─> Python ─> DuckDB ─> contrôles ─> Google Sheets ─> Tableau Public
Export Strava (archive) ─┘
```

1. **Collecte** : chaque jour, un script récupère les nouvelles sorties de la montre Garmin. L'historique d'avant août 2026 vient d'un export Strava.
2. **Stockage et calculs** : les données sont nettoyées puis agrégées par mois en SQL, dans une base DuckDB (une base SQL dans un simple fichier).
3. **Contrôles** : 121 contrôles vérifient les données avant toute publication (doublons, valeurs impossibles, mois manquants). Si un contrôle échoue, rien n'est publié.
4. **Publication** : les tables mensuelles sont envoyées dans une feuille Google Sheets, que Tableau Public relit chaque jour.

Détails : [docs/architecture.md](docs/architecture.md).

## Méthodes, en clair

- **Allure à 150 bpm** : l'allure estimée à 150 bpm à partir de toutes les sorties, ramenée à un terrain plat et à 15 °C pour comparer les mois entre eux. Si elle baisse, on court plus vite pour le même effort cardiaque.
- **Zones d'intensité** : trois zones calculées à partir de seuils cardiaques personnels : facile, modéré, intense.
- **Temps estimés** : la formule de Riegel, T2 = T1 × (D2 / D1)^1,06, appliquée à chaque record d'une distance voisine (entre la moitié et le double de la distance visée). Le scénario optimiste est la meilleure estimation, le prudent la moins bonne, le réaliste la médiane.

## Données et vie privée

- Le tableau de bord ne publie que des tables mensuelles : pas de trace GPS, pas de date au jour près, pas de titre de sortie.
- Le cardio de repos et le cardio maximum restent sur la machine locale et ne sont jamais publiés.
- Les clés d'accès (Garmin, Google) ne sont jamais dans le dépôt.

## Qualité

121 contrôles de données, 91 tests automatiques, intégration continue sur GitHub Actions.

## Lancer le projet

```
make refresh   # collecte, calculs, contrôles et publication
make check     # contrôles de données
make test      # tests automatiques
make report    # régénère ce README
```

## Outils

Python, SQL (DuckDB), Google Sheets, Tableau Public, GitHub Actions.

## Pour aller plus loin

Le dépôt contient aussi des études statistiques pré-enregistrées (hypothèse écrite avant de regarder les résultats) : [docs/etudes](docs/etudes/README.md).
