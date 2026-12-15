"""Accès au data lake, c'est-à-dire aux fichiers bruts archivés par la collecte.

Le chargeur n'a besoin que de deux opérations : lister des noms de fichiers et lire un
fichier. Ce module les fournit pour deux stockages interchangeables :

    AzureLake   le vrai : conteneur Azure Blob Storage (déploiement)
    LocalLake   un simple dossier sur disque, avec la même arborescence (tests, essai local)

Convention de nommage (écrite par la Function de collecte) :
    <feed>/dt=YYYY-MM-DD/hr=HH/<feed>_YYYYMMDDTHHMMSSZ.json.gz
    ex. station_status/dt=2026-12-14/hr=20/station_status_20261214T200800Z.json.gz
où <feed> vaut station_status (relevés) ou station_information (référentiel).

Zone de rejeu : replay/<feed>/...
    Dossier où l'on dépose à la main des fichiers qui ne viennent pas de notre collecte
    (jeu de relevés fourni par l'enseignant). Il est toujours inspecté en entier, quelle
    que soit la date des fichiers.

Contenu :
    Lake                  le « contrat » : list_names(prefix) et read(name)
    AzureLake, LocalLake  les deux implémentations
    get_lake()            choisit l'une ou l'autre selon LAKE_BACKEND
    candidate_prefixes()  les dossiers à inspecter pour trouver les fichiers récents
"""
from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path
from typing import Iterable, Protocol

from .config import Settings


class Lake(Protocol):
    """Contrat minimal d'un lake : tout objet qui a ces deux méthodes convient."""

    def list_names(self, prefix: str) -> Iterable[str]: ...
    def read(self, name: str) -> bytes: ...


class AzureLake:
    """Lake réel : un conteneur Azure Blob Storage.

    Deux façons de s'authentifier, selon ce qui est configuré : la chaîne de
    connexion (contient la clé du compte) ou l'URL du compte + identité managée.
    """

    def __init__(self, settings: Settings):
        from azure.storage.blob import BlobServiceClient

        # Le SDK Azure journalise chaque requête HTTP au niveau INFO (des dizaines de lignes
        # par exécution) : on ne garde que ses avertissements et ses erreurs.
        logging.getLogger("azure").setLevel(logging.WARNING)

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
        """Noms des blobs dont le chemin commence par `prefix` (le SDK gère la pagination)."""
        return self._container.list_blob_names(name_starts_with=prefix)

    def read(self, name: str) -> bytes:
        """Télécharge un blob et renvoie son contenu en octets (encore compressé)."""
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
    """Renvoie le lake local si LAKE_BACKEND=local, sinon le lake Azure."""
    if settings.lake_backend == "local":
        return LocalLake(settings.lake_local_dir)
    return AzureLake(settings)


def candidate_prefixes(feed: str, today: dt.date, lookback_days: int) -> list[str]:
    """Dossiers dans lesquels chercher des fichiers à charger.

    Une partition par jour sur les `lookback_days` derniers jours (du plus ancien à
    aujourd'hui), plus la zone de rejeu. Ne lister que les jours récents évite de
    reparcourir tout l'historique à chaque minute.
    """
    days = [today - dt.timedelta(days=n) for n in range(lookback_days, -1, -1)]
    return [f"{feed}/dt={d:%Y-%m-%d}/" for d in days] + [f"replay/{feed}/"]
