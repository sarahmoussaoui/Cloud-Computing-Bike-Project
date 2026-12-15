<!-- @format -->

# Projet Cloud Computing - Carte Vélib'

Carte des stations Vélib' : où reste-t-il des vélos, et quelles stations se retrouvent régulièrement à vide ?

Parcours métier : Data Engineer.

## Collecte (`collector/`)

Une Azure Function planifiée appelle l'API Vélib' chaque minute et archive la réponse brute,
compressée, dans Blob Storage. L'horodatage de collecte (UTC) figure dans le nom du fichier.

## Chargement et indicateurs (`db/`, `pipeline/`)

Les fichiers archivés sont chargés dans PostgreSQL de façon idempotente : un manifeste
(`ingested_file`) recense les fichiers déjà chargés. Les indicateurs sont calculés par station
et par heure de collecte. Tests : `pytest pipeline/tests` (variable `TEST_DB_DSN`).

## Application (`web/`)

Application Next.js + Leaflet qui lit uniquement PostgreSQL (rôle en lecture seule). Elle affiche
le dernier relevé chargé de chaque station (vélos, heure de mise à jour `last_reported`, état),
les indicateurs heure par heure avec leur couverture, et le classement des stations le plus
souvent à vide.

## Exécution locale (Docker Compose)

Sans Azure : le dossier `local-lake/` remplace Blob Storage et reçoit un jeu de test au
résultat connu.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\make-env.ps1 -Local
python tools\make_test_dataset.py .\local-lake --late
docker compose up -d --build
```

Carte : http://localhost. Pour voir le jeu de test, choisir une station puis la date 01/12/2026.

Airflow : http://localhost:8080 (utilisateur `admin`, mot de passe dans `.env`).

Si le port 80 ou 8080 est indisponible sur la machine, définir `WEB_PORT` ou `AIRFLOW_UI_PORT`
dans `.env` (par exemple `AIRFLOW_UI_PORT=8088`) et utiliser ce port.

Le DAG `velib_load` charge chaque minute les fichiers en attente et recalcule les indicateurs.
