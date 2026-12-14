"""Collecte Vélib' -> Azure Blob Storage (data lake brut).

Deux fonctions planifiées (Azure Functions, modèle Python v2) :
  * collect_station_status      : chaque minute
  * collect_station_information : toutes les 15 minutes

Chaque réponse HTTP est archivée telle quelle (octets inchangés, simplement
compressés en gzip) sous un nom qui porte l'horodatage de collecte UTC :

    station_status/dt=2026-12-14/hr=17/station_status_20261214T175003Z.json.gz

L'horodatage de collecte est donc indissociable du fichier (nom + métadonnée
`collected_at`), ce qui permet de rattacher un relevé à son heure d'origine
même s'il est chargé en base plusieurs heures plus tard (reprise, rejeu).
"""
from __future__ import annotations

import datetime as dt
import gzip
import logging
import os
import time
import urllib.error
import urllib.request

import azure.functions as func
from azure.storage.blob import BlobServiceClient, ContentSettings

GBFS_BASE_URL = os.environ.get(
    "GBFS_BASE_URL",
    "https://velib-metropole-opendata.smovengo.cloud/opendata/Velib_Metropole",
).rstrip("/")
CONTAINER = os.environ.get("DATALAKE_CONTAINER", "velib-raw")
HTTP_TIMEOUT_S = 15
HTTP_ATTEMPTS = 3

app = func.FunctionApp()
_blob_service: BlobServiceClient | None = None # a global variable to hold the BlobServiceClient instance


def _service() -> BlobServiceClient:
    """Client Blob réutilisé d'une exécution à l'autre (instance chaude).""" 
    global _blob_service
    if _blob_service is None:
        conn = os.environ.get("DATALAKE_CONNECTION_STRING")
        if conn:
            _blob_service = BlobServiceClient.from_connection_string(conn)
        else:
            # Variante sans secret : identité managée + rôle
            # « Storage Blob Data Contributor » sur le compte de stockage.
            from azure.identity import DefaultAzureCredential

            _blob_service = BlobServiceClient(
                os.environ["DATALAKE_ACCOUNT_URL"], credential=DefaultAzureCredential()
            )
    return _blob_service


def _fetch(url: str) -> bytes:
    """GET avec quelques tentatives rapprochées (on reste dans la minute)."""
    last_error: Exception | None = None
    for attempt in range(1, HTTP_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "velib-collector/1.0"})
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status}")
                return resp.read()
        except (urllib.error.URLError, TimeoutError, RuntimeError) as exc:
            last_error = exc
            logging.warning("Tentative %s/%s en échec pour %s : %s", attempt, HTTP_ATTEMPTS, url, exc)
            time.sleep(2 * attempt)
    raise RuntimeError(f"Collecte impossible pour {url}") from last_error


def blob_name(feed: str, collected_at: dt.datetime) -> str:
    return (
        f"{feed}/dt={collected_at:%Y-%m-%d}/hr={collected_at:%H}/"
        f"{feed}_{collected_at:%Y%m%dT%H%M%SZ}.json.gz"
    )


def collect(feed: str) -> str:
    url = f"{GBFS_BASE_URL}/{feed}.json"
    raw = _fetch(url)
    # Horodatage de collecte = instant où la réponse a été reçue (UTC).
    collected_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    name = blob_name(feed, collected_at)
    _service().get_blob_client(CONTAINER, name).upload_blob(
        gzip.compress(raw),
        overwrite=True,
        content_settings=ContentSettings(content_type="application/gzip"),
        metadata={
            "collected_at": collected_at.isoformat(),
            "source_url": url,
            "raw_bytes": str(len(raw)),
        },
    )
    logging.info("Archivé %s (%s octets bruts)", name, len(raw))
    return name


@app.timer_trigger(schedule="0 * * * * *", arg_name="timer", run_on_startup=False, use_monitor=True) # schedule every minute at 0 seconds
def collect_station_status(timer: func.TimerRequest) -> None:
    if timer.past_due:
        logging.warning("Déclenchement en retard : la minute sera horodatée à l'heure réelle de collecte.")
    collect("station_status")


@app.timer_trigger(schedule="30 */15 * * * *", arg_name="timer", run_on_startup=False, use_monitor=True) # schedule every 15 minutes at 30 seconds
def collect_station_information(timer: func.TimerRequest) -> None:
    collect("station_information")
