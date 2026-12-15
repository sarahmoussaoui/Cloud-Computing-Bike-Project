"""Paramètres du chargeur, lus dans les variables d'environnement.

Pourquoi des variables d'environnement : le même code tourne sans modification dans
les tests, sur un poste de développement et sur la VM ; seul l'environnement change.
Aucun secret (mot de passe, clé de stockage) n'est donc écrit dans le code.

Contenu :
    Settings        objet non modifiable qui regroupe tous les paramètres
    get_settings()  construit un Settings à partir de os.environ
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Tous les paramètres du chargeur. `frozen=True` : on ne peut pas les modifier en cours de route."""

    db_dsn: str                # adresse de la base, ex. postgresql://user:mdp@hote:5432/velib
    lake_backend: str          # "azure" ou "local"
    lake_connection_string: str | None   # accès Azure par chaîne de connexion (avec clé)
    lake_account_url: str | None         # ou accès Azure sans secret (identité managée)
    lake_container: str                  # conteneur Blob qui contient les fichiers bruts
    lake_local_dir: str                  # dossier utilisé quand lake_backend = "local"
    lookback_days: int         # profondeur de recherche des fichiers en attente
    max_files_per_run: int     # borne la durée d'une exécution du DAG
    retention_days: int        # 0 = on garde tout le détail à la minute


def get_settings() -> Settings:
    """Lit les variables d'environnement et applique les valeurs par défaut.

    Seule VELIB_DB_DSN est obligatoire (KeyError si elle manque) ; tout le reste a
    une valeur par défaut raisonnable.
    """
    env = os.environ
    return Settings(
        db_dsn=env["VELIB_DB_DSN"],
        lake_backend=env.get("LAKE_BACKEND", "azure").lower(),
        lake_connection_string=env.get("DATALAKE_CONNECTION_STRING") or None,
        lake_account_url=env.get("DATALAKE_ACCOUNT_URL") or None,
        lake_container=env.get("DATALAKE_CONTAINER", "velib-raw"),
        lake_local_dir=env.get("LAKE_LOCAL_DIR", "/opt/airflow/local-lake"),
        lookback_days=int(env.get("LOOKBACK_DAYS", "7")),
        max_files_per_run=int(env.get("MAX_FILES_PER_RUN", "200")),
        retention_days=int(env.get("RETENTION_DAYS", "45")),
    )
