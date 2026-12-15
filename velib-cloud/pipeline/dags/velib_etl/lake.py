"""Accès au data lake brut : Azure Blob Storage, ou un dossier local pour les tests.

Convention de nommage (écrite par la Function de collecte) :
    <feed>/dt=YYYY-MM-DD/hr=HH/<feed>_YYYYMMDDTHHMMSSZ.json.gz
Les fichiers rejoués à la main sont déposés sous replay/<feed>/...
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Iterable, Protocol

from .config import Settings


class Lake(Protocol):
    def list_names(self, prefix: str) -> Iterable[str]: ...
    def read(self, name: str) -> bytes: ...


class AzureLake:
    def __init__(self, settings: Settings):
        from azure.storage.blob import BlobServiceClient

        if settings.lake_connection_string:
            service = BlobServiceClient.from_connection_string(settings.lake_connection_string)
        elif settings.lake_account_url:
            # Sans secret : identité managée de la VM + rôle « Storage Blob Data Reader ».
            from azure.identity import DefaultAzureCredential

            service = BlobServiceClient(settings.lake_account_url, credential=DefaultAzureCredential())
        else:
            raise RuntimeError("DATALAKE_CONNECTION_STRING ou DATALAKE_ACCOUNT_URL est requis")
        self._container = service.get_container_client(settings.lake_container)

    def list_names(self, prefix: str) -> Iterable[str]:
        return self._container.list_blob_names(name_starts_with=prefix)

    def read(self, name: str) -> bytes:
        return self._container.download_blob(name).readall()


class LocalLake:
    """Même arborescence que le conteneur, mais sur disque (développement, tests)."""

    def __init__(self, root: str | Path):
        self._root = Path(root)

    def list_names(self, prefix: str) -> Iterable[str]:
        if not self._root.exists():
            return []
        names = (p.relative_to(self._root).as_posix() for p in self._root.rglob("*") if p.is_file())
        return sorted(n for n in names if n.startswith(prefix))

    def read(self, name: str) -> bytes:
        return (self._root / name).read_bytes()


def get_lake(settings: Settings) -> Lake:
    if settings.lake_backend == "local":
        return LocalLake(settings.lake_local_dir)
    return AzureLake(settings)


def candidate_prefixes(feed: str, today: dt.date, lookback_days: int) -> list[str]:
    """Partitions journalières à inspecter + zone de rejeu (toujours inspectée)."""
    days = [today - dt.timedelta(days=n) for n in range(lookback_days, -1, -1)]
    return [f"{feed}/dt={d:%Y-%m-%d}/" for d in days] + [f"replay/{feed}/"]
