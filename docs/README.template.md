# Analyse de course à pied (Strava et Garmin)

Projet de data analyse sur {{period_months}} mois de course à pied : collecte automatique des données de la montre, contrôle qualité, tables mensuelles et tableau de bord public mis à jour chaque jour.

**[Live dashboard]({{tableau_url}})** (Tableau Public)

### Records

![Page Records du tableau de bord](docs/img/records.png)

### Estimations

![Page Estimations du tableau de bord](docs/img/estimations.png)

### Forme

![Page Forme du tableau de bord](docs/img/forme.png)

### Volume

![Page Volume du tableau de bord](docs/img/volume.png)

## Chiffres clés

{{total_km}} km sur {{n_runs}} sorties, de {{first_month}} à {{last_month}}.

**Records**

{{records_table}}

**Temps estimés** (calculés à partir des records, voir « Méthodes »)

{{scenarios_table}}

**Cardio** : à 150 bpm, l'allure estimée est passée de {{pace150_first}} à {{pace150_last}} /km entre {{pace150_first_month}} et {{pace150_last_month}} (moyennes sur 3 mois).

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
3. **Contrôles** : {{n_checks}} contrôles vérifient les données avant toute publication (doublons, valeurs impossibles, mois manquants). Si un contrôle échoue, rien n'est publié.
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

{{n_checks}} contrôles de données, {{n_tests}} tests automatiques, intégration continue sur GitHub Actions.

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
