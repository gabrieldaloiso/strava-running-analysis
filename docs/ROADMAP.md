# Feuille de route

Sept missions, chacune avec un outil principal, un livrable concret et un contrôle.
L'environnement (ingestion des fichiers GPS, base DuckDB, correction automatique) est déjà en place.
Tout le reste, c'est toi.

| # | Mission | Outil | Durée | Contrôle |
|---|---|---|---|---|
| 0 | Installer l'environnement | Terminal | 30 min | `build` sans erreur |
| 1 | Explorer les données brutes | SQL (DuckDB) | 1 h | Réponses dans le fichier |
| 2 | Nettoyer les activités | **Power Query** (Excel) | 2 à 3 h | `make check` |
| 2 bis | Refaire le nettoyage en SQL et réconcilier | SQL | 1 h 30 | 0 écart |
| 3 | Analyser l'entraînement | **Excel** (TCD, formules, graphiques) | 2 à 3 h | Onglet Synthèse |
| 4 | Calculer les meilleurs efforts depuis le GPS | **SQL** avancé | 3 à 4 h | `make check` |
| 5 | Records et progression | SQL (fenêtres) | 1 h 30 | `make check` |
| 6 | Prévisions et marathon | **Python** (pandas, scikit-learn) | 4 à 6 h | Backtest |
| 7 | Dashboard et restitution | **Power BI** ou Tableau | 3 à 4 h | Revue avec moi |

Quand tu bloques, envoie-moi : la mission, ta requête ou ta formule, le message d'erreur ou le résultat obtenu, et ce que tu attendais.

---

## Mission 0 : installation

1. **Python** 3.11 ou plus, puis à la racine du repo :
   - Mac / Linux : `make setup` puis `make build`
   - Windows (pas de `make`) :
     ```
     python -m venv .venv
     .venv\Scripts\pip install -r requirements.txt
     .venv\Scripts\python src\strava_env\build.py
     ```
   `build` lit les 128 traces GPS et crée `data/strava.duckdb` (environ 1 minute).
2. **DuckDB CLI** (dernière version) : `brew install duckdb` sur Mac, `winget install DuckDB.cli` sur Windows.
   `make sql` (ou `duckdb -ui data/strava.duckdb`) ouvre une interface web de requêtage dans ton navigateur.
   Alternative : DBeaver Community, gratuit, avec le driver DuckDB.
3. **Excel** Microsoft 365 (licence étudiante ISEN). Power Query est dans l'onglet Données.
   Sur Mac, l'éditeur Power Query existe mais il est plus limité : si un bouton manque, la même étape s'écrit dans la barre de formule M.
4. **Outil de dashboard** pour la mission 7 : Power BI Desktop si tu es sur Windows (le plus demandé en offre d'emploi), sinon Tableau Public (gratuit, Mac et Windows).
5. Lis `docs/data_dictionary.md` en entier. Dix minutes qui t'éviteront des heures.

**Contrôle** : `build` affiche `Tracks read: 128  failed: 1` et `track_points: 346,641 rows`.

---

## Mission 1 : exploration SQL

**Tu apprends** : SELECT, WHERE, GROUP BY, agrégats, valeurs manquantes, première fonction de fenêtre.
**Fichier** : `sql/01_exploration.sql`, six questions à résoudre.

Règle de base : on ne nettoie pas avant d'avoir regardé. Chaque réponse est un constat sur la qualité des données que tu réutiliseras.

Pièges :
- Tout est en texte dans `raw_activities`. `max("Distance_1")` compare des chaînes, donc `'9999' > '10070'`. Il faut un `CAST`.
- Les noms de colonnes avec accents, espaces ou apostrophes : `"Type d'activité"` entre guillemets doubles.

---

## Mission 2 : nettoyage dans Power Query

**Tu apprends** : import CSV, typage avec paramètres régionaux, fusion de requêtes (jointure), colonnes calculées en M, export propre.
**Entrée** : `data/raw/strava_export/activities.csv`
**Livrables** : `excel/training_analysis.xlsx` (qui contient ta requête) et `data/exports/runs_clean.csv`

### Spécification (contrat à respecter exactement)

Règles :
- garder uniquement `Type d'activité` = `Course à pied`
- exclure les courses de moins de 1 km

Colonnes de sortie, dans cet ordre :

| Colonne | Calcul |
|---|---|
| `activity_id` | `ID de l'activité`, nombre entier |
| `start_time` | Date de départ convertie, au format texte ISO `AAAA-MM-JJTHH:MM:SS` |
| `name` | `Nom de l'activité` |
| `distance_km` | Deuxième colonne `Distance` (mètres) / 1000, arrondi à 2 décimales |
| `elapsed_time_s` | `Temps écoulé` |
| `moving_time_s` | `Durée de déplacement` |
| `pace_s_per_km` | `moving_time_s / distance_km`, arrondi à l'entier |
| `elevation_gain_m` | `Dénivelé positif` |
| `avg_hr` | `Fréquence cardiaque moyenne` |
| `max_hr` | `Fréquence cardiaque max.` (la première) |
| `avg_cadence_spm` | `Cadence moyenne` × 2 |
| `gear` | `Matériel utilisé pour l'activité` |
| `is_paused_a_lot` | Vrai si `elapsed_time_s > 1,2 × moving_time_s` |

Tu peux ajouter des colonnes (par exemple `start_dt` en vrai type date pour Excel), mais pas en retirer.

### Étapes guidées

1. **Import** : Données > Obtenir des données > À partir d'un fichier > Texte/CSV.
   Origine du fichier : `65001 : Unicode (UTF-8)`, délimiteur virgule. Clique sur **Transformer les données**, pas Charger.
2. **Filtrer** sur `Type d'activité`, puis **Choisir les colonnes** utiles.
3. **Typage** : la distance en mètres est écrite avec un point (`10070.8`). En paramètres régionaux français, Power Query la lirait comme `100708`.
   Clic droit sur la colonne > Modifier le type > *Utilisation des paramètres régionaux* > Nombre décimal, Anglais (États-Unis).
   C'est le piège n°1 de Power Query en France.
4. **Dates françaises** (la partie intéressante) :
   - Crée une petite table `mois_fr` (Accueil > Entrer des données) : `janv.` → `01`, `févr.` → `02`, et ainsi de suite.
   - Sur la colonne date : Fractionner la colonne > Par délimiteur (espace), pour isoler jour, mois, année et heure. Nettoie la virgule après l'année.
   - **Fusionner des requêtes** avec `mois_fr` sur le mois (c'est une jointure gauche), développe le numéro.
   - Recompose une date avec une colonne personnalisée, par exemple :
     `DateTime.FromText([annee] & "-" & [mois_num] & "-" & Text.PadStart([jour], 2, "0") & "T" & [heure])`
   - Garde-la en `start_dt` (type date/heure) et crée `start_time` avec `DateTime.ToText([start_dt], "yyyy-MM-ddTHH:mm:ss")`.
5. **Colonnes calculées** : Ajouter une colonne > Colonne personnalisée. Exemples :
   `Number.Round([moving_time_s] / [distance_km], 0)` et `[elapsed_time_s] > 1.2 * [moving_time_s]`
6. **Renomme** selon le contrat, remets dans l'ordre, vérifie chaque type (icône à gauche du nom de colonne).
7. Ouvre **Affichage > Qualité de la colonne et Distribution** : c'est l'équivalent visuel de ta mission 1.
8. **Charger dans** une feuille `runs_clean`, sous forme de tableau.
9. **Export** : copie la feuille dans un nouveau classeur, Enregistrer sous > `CSV UTF-8`, dans `data/exports/runs_clean_powerquery.csv`.
   Ce fichier sert seulement à la réconciliation de la mission 2 bis. `data/exports/runs_clean.csv` est maintenant écrit par `sql/02_clean_runs.sql`.
   Le séparateur `;` et la virgule décimale d'Excel en français sont acceptés par le correcteur.
10. `make check` (Windows : `.venv\Scripts\python checks\check.py`).

Bonus pro : ouvre l'Éditeur avancé et lis le code M généré. Renomme chaque étape avec un nom clair (`Filtre course`, `Distance en km`...). En entretien, montrer une requête aux étapes nommées fait la différence.

---

## Mission 2 bis : même nettoyage en SQL, puis réconciliation

**Tu apprends** : conversions, jointure sur table de correspondance, vues, contrôle de cohérence entre deux sources.
**Fichier** : `sql/02_clean_runs.sql`

En entreprise, deux équipes calculent souvent le même indicateur avec deux outils. Savoir prouver qu'ils donnent le même résultat est une vraie compétence.
Objectif : vue `runs_clean` en SQL, puis requête qui compare ta vue au CSV Power Query et renvoie **0 ligne d'écart**.

---

## Mission 3 : analyse de l'entraînement dans Excel

**Tu apprends** : tableaux croisés dynamiques, segments, graphiques combinés, formules conditionnelles, synthèse.
**Fichier** : `excel/training_analysis.xlsx`, à partir de la feuille `runs_clean`.

Un onglet par question :
1. **Volume hebdo** : colonne `NO.SEMAINE.ISO` + année, TCD km par semaine, graphique combiné (barres : km, courbe : sortie la plus longue).
2. **Tendance** : volume moyen des 12 dernières semaines contre toute la période, avec `MOYENNE.SI.ENS` sur une colonne de dates. La date de fin doit être une cellule, pas une valeur écrite dans la formule.
3. **Types de sorties** : tranches de distance (< 5, 5 à 8, 8 à 12, 12 à 18, 18 km et plus), nombre de sorties et part du volume total.
4. **Chaussures** : allure moyenne et km cumulés par paire, avec un segment. Attention : le champ est vide sur une partie des courses, dis-le dans ta conclusion.
5. **Allure et FC** : nuage de points `pace_s_per_km` en fonction de `avg_hr`, `COEFFICIENT.CORRELATION`, puis une phrase d'interprétation.
6. **Synthèse** : 5 constats chiffrés, une phrase chacun, rédigés pour quelqu'un qui ne regardera que cet onglet.

Format des allures : une allure en secondes s'affiche en `m:ss` avec `=valeur/86400` et le format personnalisé `m:ss`.

L'onglet Synthèse, c'est l'exercice le plus proche du métier de Business Analyst : transformer des chiffres en décisions.

---

## Mission 4 : meilleurs efforts en SQL

**Tu apprends** : self join, ASOF JOIN, fonctions de fenêtre, optimisation, raisonnement sur des séries temporelles.
**Fichier** : `sql/03_best_efforts.sql` (définition précise et étapes à l'intérieur)
**Livrable** : `data/exports/best_efforts.csv`

C'est le cœur technique du projet. Strava ne fournit pas ces données dans l'export : tu les reconstruis à partir de 347 000 points GPS.

Démarche :
1. Choisis une course de 5 à 6 km et calcule son meilleur 1 km avec un self join simple. Vérifie le résultat à la main sur quelques points.
2. Regarde le nombre de lignes intermédiaires. Comprends pourquoi le self join ne passe pas à l'échelle.
3. Passe à l'ASOF JOIN, compare les deux résultats sur la même course.
4. Généralise, puis `make check`.

Bonus d'analyste : ajoute `distance_source` à ta vue et regarde d'où viennent tes records. Certains de tes records viennent d'une trace `haversine`. Qu'est-ce que ça implique pour sa fiabilité ? Écris-le dans tes limites.

---

## Mission 5 : records et progression

**Fichier** : `sql/04_records_progression.sql`
**Livrables** : `data/exports/personal_records.csv`, `data/exports/monthly_best.csv`

Puis, dans Excel ou directement dans le dashboard : courbe du record 5 km et 10 km dans le temps, en escalier.

---

## Mission 6 : prévisions et marathon (Python)

**Fichier** : `notebooks/02_modeling.ipynb` (le notebook `01_connect.ipynb` montre comment lire la base)
**Tu apprends** : pandas, régression, validation temporelle, intervalles de confiance, esprit critique sur un modèle.

### 6a. Modèles de référence (formules connues)

- **Riegel** : `T2 = T1 × (D2 / D1) ^ 1.06`. Prédis le marathon à partir de chacun de tes records (5, 10, 15, 21 km). Les prédictions sont-elles cohérentes entre elles ?
- **VDOT de Daniels** (avec `v` en m/min et `t` en minutes) :
  - `VO2 = -4.60 + 0.182258 × v + 0.000104 × v²`
  - `%max = 0.8 + 0.1894393 × e^(-0.012778 × t) + 0.2989558 × e^(-0.1932605 × t)`
  - `VDOT = VO2 / %max`
  - Calcule ton VDOT pour chaque record, puis cherche le temps marathon qui donne le même VDOT (recherche par dichotomie ou `scipy.optimize.brentq`).

### 6b. Ton propre exposant de fatigue

Régression linéaire de `log(temps)` sur `log(distance)` avec tes records. La pente, c'est ton exposant de Riegel personnel.
Compare-le à 1,06. Un exposant plus élevé veut dire que tu ralentis plus que la moyenne quand la distance augmente : profil rapide sur le court, endurance moins développée.

### 6c. Modèle de progression

Sur `monthly_best` (5 km et 10 km) :
- régression linéaire du temps en fonction du nombre de jours depuis le début
- modèle à plateau `t(x) = a + b × e^(-c × x)` avec `scipy.optimize.curve_fit` (la progression ralentit avec le temps)
- **validation temporelle** : entraîne sur tout sauf les 2 derniers mois, prédis ces 2 mois, calcule l'erreur moyenne (MAE). Jamais de découpage aléatoire sur une série temporelle.
- prévision à 3 et 6 mois avec intervalle de confiance (`statsmodels`, `get_prediction`)
- question métier : à quelle date le modèle te fait passer sous un seuil que tu choisis ?

### 6d. Prédiction marathon finale

Combine : prédiction VDOT, prédiction avec ton exposant personnel, et effet du volume.
Pour le volume, lis l'étude de Vickers et Vertosick (2016, *BMC Sports Science, Medicine and Rehabilitation*) qui intègre le kilométrage hebdomadaire dans la prédiction, et compare à ton volume réel (mission 3).
Livrable : une fourchette (optimiste, réaliste, prudente) avec la justification de chaque hypothèse.

Limites à écrire : pas de chrono officiel, peu de points par mois, records à l'entraînement, distance GPS imparfaite sur certaines traces, aucune sortie au delà de 30 km.

---

## Mission 7 : dashboard et restitution

**Sources** : les CSV de `data/exports/`.
Trois pages :
1. **Entraînement** : volume hebdo, charge sur 4 semaines glissantes, répartition des sorties.
2. **Performances** : records, progression en escalier, allure en fonction de la distance.
3. **Prévisions** : courbe de progression avec intervalle, fourchette marathon.

Power BI : une table de dates, des mesures DAX (`Volume 4 semaines = CALCULATE(SUM(...), DATESINPERIOD(...))`), des segments.
Tableau : champs calculés, paramètres, publication sur Tableau Public.

Puis le README : contexte, questions métier, pipeline, 3 à 5 résultats clés avec captures, limites, et comment reproduire.
Aucune carte, aucune coordonnée GPS dans les captures.

---

## Pour le CV, à la fin

- Repo GitHub public (sans `data/`), README avec captures du dashboard.
- Une ligne de CV du genre : *« Analyse de 129 sorties et 347 000 points GPS : pipeline SQL (DuckDB), nettoyage Power Query, modélisation de la progression et prédiction marathon en Python, dashboard Power BI. »*
- Sois prêt à expliquer en entretien : l'ASOF JOIN, le piège des paramètres régionaux, pourquoi une validation temporelle, et les limites de ta prédiction.
