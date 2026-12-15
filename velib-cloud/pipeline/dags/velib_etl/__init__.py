"""Paquet velib_etl : chargement des relevés Vélib' archivés (data lake) vers PostgreSQL.

Ce paquet ne dépend pas d'Airflow : ce sont des fonctions Python ordinaires, que le DAG
appellera plus tard et que les tests appellent directement.

Trajet d'un fichier à travers les modules :

    lake.py        liste et lit les fichiers bruts (Azure Blob Storage ou dossier local)
    parse.py       décompresse le fichier, lit le JSON et le transforme en lignes
    load.py        trouve les fichiers pas encore chargés et les écrit en base
    indicators.py  recalcule les indicateurs des heures concernées

Modules de service :

    config.py      paramètres lus dans les variables d'environnement
    db.py          connexion PostgreSQL et verrou « un seul chargeur à la fois »
    runner.py      enchaîne les étapes (points d'entrée pour Airflow)
    __main__.py    petite ligne de commande : python -m velib_etl backlog | run-once
"""
