"""Configuration lue dans les variables d'environnement (voir .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    db_dsn: str
    lake_backend: str          # "azure" ou "local"
    lake_connection_string: str | None
    lake_account_url: str | None
    lake_container: str
    lake_local_dir: str
    lookback_days: int         # profondeur de recherche des fichiers en attente
    max_files_per_run: int     # borne la durée d'une exécution du DAG
    retention_days: int        # 0 = on garde tout le détail à la minute


def get_settings() -> Settings:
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
