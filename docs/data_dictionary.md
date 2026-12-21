# Dictionnaire des données

Les tables qui alimentent le tableau de bord. Chaque ligne est un mois ou un total, jamais une sortie. Les temps et les allures existent en secondes (`_s`), en fraction de jour (`_day`) et en texte lisible (`_label`).

| Table | Une ligne par | Contenu principal | Page |
|---|---|---|---|
| `personal_records` | distance | `time_label` (meilleur temps), `pace_label` (allure au km), `month_label` (mois du record) | Records |
| `record_progression_monthly` | mois et distance | `record_label` (record à la fin du mois), `is_new_record` (record battu ce mois-là) | Records |
| `forecast_scenarios` | distance | `prudent_label`, `realiste_label`, `optimiste_label`, `record_label` | README |
| `forecast_scenarios_monthly` | mois, distance et scénario | `time_label` (temps estimé avec les records connus à la fin du mois), `is_latest` (mois en cours) | Estimations |
| `fitness_index` | mois | `pace_label` (allure à 150 bpm, sur le plat, à 15 °C), `is_complete` (faux pour le mois en cours) | Forme |
| `cardio_monthly` | mois | `hr_ref_pace` (cardio moyen des sorties entre 4:15 et 5:15 /km), `n_runs_ref` (nombre de ces sorties, 2 au minimum) | Forme |
| `intensity_monthly` | mois | `easy_pct`, `moderate_pct`, `hard_pct` (part du temps dans chaque zone de cardio) | Forme |
| `volume_monthly` | mois | `distance_km`, `n_runs`, `longest_run_km` | Volume |
| `overview_kpis` | total | `total_km`, `n_runs`, premier et dernier mois | Volume |
