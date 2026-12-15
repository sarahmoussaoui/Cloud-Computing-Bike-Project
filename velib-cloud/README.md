# Projet Cloud Computing - Carte Vélib'

Carte des stations Vélib' : où reste-t-il des vélos, et quelles stations se retrouvent régulièrement à vide ?

Parcours métier : Data Engineer.

## Collecte (collector/)

Une Azure Function planifiée appelle l'API Vélib' chaque minute et archive la réponse brute,
compressée, dans Blob Storage. L'horodatage de collecte (UTC) figure dans le nom du fichier.

## Chargement et indicateurs (`db/`, `pipeline/`)

Les fichiers archivés sont chargés dans PostgreSQL de façon idempotente : un manifeste
(`ingested_file`) recense les fichiers déjà chargés. Les indicateurs sont calculés par station
et par heure de collecte. Tests : `pytest pipeline/tests` (variable `TEST_DB_DSN`).
