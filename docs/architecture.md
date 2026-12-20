# Architecture

Le projet suit une chaîne simple : collecter, stocker, contrôler, publier, afficher.

```
Garmin Connect (API)   ─┐
                        ├─> Python ─> DuckDB ─> contrôles ─> Google Sheets ─> Tableau Public
Export Strava (archive) ─┘
```

## 1. Collecte

- **Garmin** : un script Python appelle l'API personnelle Garmin Connect et ne récupère que les sorties nouvelles depuis la dernière exécution.
- **Strava** : un export unique couvre l'historique d'avant la montre Garmin. Il ne change plus.
- Quand une même sortie existe dans les deux sources, elle n'est gardée qu'une fois.

## 2. Stockage : DuckDB, en quatre étages

DuckDB est une base SQL dans un seul fichier, sans serveur à installer.

| Étage | Contenu |
|---|---|
| Brut | Les données telles qu'elles arrivent, jamais modifiées |
| Nettoyé | Unités harmonisées, colonnes renommées, doublons retirés |
| Sorties | Une ligne par sortie, avec ses indicateurs |
| Tables finales | Une table mensuelle par page du tableau de bord |

Garder l'étage brut intact permet de tout recalculer si une règle change.

## 3. Contrôles

Avant chaque publication, des contrôles vérifient par exemple :

- aucune sortie en double ;
- pas d'allure ou de cardio impossible ;
- chaque mois présent dans les tables finales ;
- aucune donnée privée dans ce qui sera publié.

Si un contrôle échoue, la publication est annulée et une notification s'affiche sur le Mac.

## 4. Publication

Les tables finales sont écrites dans une feuille Google Sheets publique, un onglet par page du tableau de bord. Tableau Public gratuit ne lit que des sources en ligne, d'où ce passage par Google Sheets. Il relit la feuille chaque jour.

## 5. Automatisation

Une tâche planifiée du Mac (launchd) lance la chaîne toutes les heures, jusqu'à ce que la mise à jour du jour réussisse.

## Organisation du dépôt

| Dossier | Rôle |
|---|---|
| `src/running/` | Code Python : collecte (`ingest/`), indicateurs (`features/`), modèles (`models/`), README et études (`report/`), publication |
| `sql/` | Requêtes SQL des étages |
| `checks/` | Contrôles des données et recherche de données privées |
| `tests/` | Tests automatiques, sur données inventées |
| `docs/` | Documentation, études et images |
| `config/` | Réglages : chaussures, sorties exclues, tâche planifiée. Les seuils cardiaques personnels y restent en local |
| `notebooks/` | Exemple de lecture de la base |
| `excel/` | Analyse ponctuelle faite dans Excel |
| `.github/workflows/` | Intégration continue |
| `data/`, `logs/` | Données, base DuckDB et journaux, en local seulement (non versionnés) |
