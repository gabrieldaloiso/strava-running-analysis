# Études

Chaque étude suit le même format : une question, les données utilisées, la méthode, puis un critère de réussite. Le critère est écrit et commité **avant** le premier calcul (10/12/2026). Il ne change plus ensuite. Si un résultat ne remplit pas son critère, il est publié comme tel.

La section « Résultat » de chaque fiche est générée par `make report` à partir des données du jour.

| # | Étude | Question | Période |
|---|---|---|---|
| 1 | [Forme](01_forme.md) | Ma forme progresse-t-elle, à conditions égales ? | Septembre 2025 à aujourd'hui |
| 2 | [Prévisions](02_previsions.md) | Quel temps puis-je courir sur 5 km, 10 km, semi et marathon ? | Septembre 2025 à aujourd'hui |
| 3 | [Endurance](03_endurance.md) | Qu'est-ce qui me limite sur les longues distances ? | Septembre 2025 à aujourd'hui |
| 4 | [Charge et récupération](04_charge_recuperation.md) | Le repos et la fatigue changent-ils mes performances ? | Septembre 2025 à aujourd'hui |
| 5 | [Foulée et chaussures](05_foulee_chaussures.md) | Ma foulée se dégrade-t-elle, et mes chaussures changent-elles quelque chose ? | Août 2026 à aujourd'hui (montre Garmin) |

## Règles communes

- **Sources** : 142 sorties au 09/12/2026. Strava (septembre 2025 à août 2026, téléphone) et Garmin Forerunner 165 (depuis le 13/08/2026). La montre n'est portée que pendant les sorties : aucune donnée de journée ni de nuit.
- **Fréquence cardiaque** : sur les enregistrements téléphone, le cardio n'arrive qu'environ un point sur cinq. Il est prolongé jusqu'à 10 s maximum. Une sortie est utilisable si au moins 80 % de ses points ont un cardio après prolongation.
- **Zones cardiaques** : celles de Garmin (cardio max et cardio de repos réglés dans le profil), appliquées à tout l'historique.
- **Météo** : température, humidité et vent de l'air, pris dans les archives Open-Meteo à l'heure de départ. La position de départ est arrondie à 0,1° (environ 10 km), utilisée seulement pour la requête et jamais publiée. La température de la montre n'est pas utilisée, car la chaleur du corps la fausse.
- **Efforts appuyés** : un effort est appuyé s'il est à 5 % ou moins du record à date sur sa distance.
- **Incertitude** : chaque effet est donné avec un intervalle à 95 %, calculé par bootstrap par semaine (on tire des semaines entières au hasard, pour respecter la dépendance entre sorties proches).
- **Confidentialité** : aucune donnée brute ni série quotidienne n'est publiée. Seuls les résultats agrégés le sont.
