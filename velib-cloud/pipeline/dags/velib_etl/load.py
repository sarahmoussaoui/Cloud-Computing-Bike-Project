"""Chargement idempotent des fichiers en attente.

Principe de la reprise sur erreur
---------------------------------
Le chargeur ne reçoit aucun événement et ne mémorise aucune position de
lecture. À chaque exécution il compare deux états :

    fichiers présents dans le data lake  -  fichiers inscrits dans `ingested_file`

La différence est la file d'attente. Un fichier et sa ligne de manifeste sont
écrits dans LA MÊME transaction : après un arrêt brutal, un fichier est soit
entièrement chargé et inscrit, soit absent de la base et donc encore en attente.
Rien à redéposer, rien à relancer à la main.

Contenu du fichier
------------------
Requêtes SQL (constantes) :
    _INSERT_STATUS    insère les relevés ; en cas de doublon (station, minute) garde le plus récent
    _UPSERT_STATION   insère ou met à jour une station du référentiel
    _INSERT_MANIFEST  inscrit un fichier dans ingested_file (sans effet s'il y est déjà)

Fonctions :
    list_archived()  fichiers présents dans le lake
    list_pending()   fichiers présents dans le lake mais absents du manifeste = file d'attente
    _load_one()      charge UN fichier, dans une transaction
    load_pending()   charge un lot de fichiers en attente et renvoie un bilan chiffré

« Idempotent » : charger deux fois le même fichier donne le même résultat qu'une seule
fois. C'est ce qui rend une relance sans danger.
"""
from __future__ import annotations

import datetime as dt
import logging

from psycopg2.extras import execute_values

from .config import Settings
from .lake import Lake, candidate_prefixes
from .parse import (
    RejectedFile,
    collected_at_of,
    decode,
    feed_last_updated,
    parse_information,
    parse_status,
)

log = logging.getLogger(__name__)
UTC = dt.timezone.utc
FEEDS = ("station_information", "station_status")

_INSERT_STATUS = """
INSERT INTO station_status_minute AS t (
    station_id, minute_ts, collected_at, last_reported, num_bikes_available,
    num_mechanical, num_ebike, num_docks_available, is_installed, is_renting,
    is_returning, blob_name)
VALUES %s
ON CONFLICT (station_id, minute_ts) DO UPDATE SET
    collected_at = EXCLUDED.collected_at,
    last_reported = EXCLUDED.last_reported,
    num_bikes_available = EXCLUDED.num_bikes_available,
    num_mechanical = EXCLUDED.num_mechanical,
    num_ebike = EXCLUDED.num_ebike,
    num_docks_available = EXCLUDED.num_docks_available,
    is_installed = EXCLUDED.is_installed,
    is_renting = EXCLUDED.is_renting,
    is_returning = EXCLUDED.is_returning,
    blob_name = EXCLUDED.blob_name
-- Au plus une observation par station et par minute : si deux fichiers tombent
-- dans la même minute on garde le plus récent, quel que soit l'ordre de chargement.
WHERE (EXCLUDED.collected_at, EXCLUDED.blob_name) > (t.collected_at, t.blob_name)
"""

_UPSERT_STATION = """
INSERT INTO station AS s (station_id, station_code, name, lat, lon, capacity, info_collected_at)
VALUES %s
ON CONFLICT (station_id) DO UPDATE SET
    station_code = EXCLUDED.station_code,
    name = EXCLUDED.name,
    lat = EXCLUDED.lat,
    lon = EXCLUDED.lon,
    capacity = EXCLUDED.capacity,
    info_collected_at = EXCLUDED.info_collected_at
WHERE EXCLUDED.info_collected_at >= s.info_collected_at
"""

_INSERT_MANIFEST = """
INSERT INTO ingested_file (blob_name, feed, collected_at, feed_last_updated,
                           status, row_count, error, aggregated)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (blob_name) DO NOTHING
"""


def list_archived(lake: Lake, feed: str, today: dt.date, lookback_days: int) -> list[str]:
    """Noms des fichiers .json / .json.gz du flux, dans les dossiers à inspecter (triés)."""
    names: set[str] = set()
    for prefix in candidate_prefixes(feed, today, lookback_days):
        names.update(n for n in lake.list_names(prefix) if n.endswith((".json", ".json.gz")))
    return sorted(names)


def list_pending(conn, lake: Lake, feed: str, today: dt.date, lookback_days: int) -> tuple[list[str], int]:
    """Calcule la file d'attente : fichiers archivés qui ne sont pas dans ingested_file.

    Renvoie (fichiers en attente, nombre de fichiers archivés vus). Les fichiers en
    attente sont triés sur leur nom, qui contient l'horodatage : on charge donc dans
    l'ordre de collecte.
    """
    archived = list_archived(lake, feed, today, lookback_days)
    with conn.cursor() as cur:
        cur.execute("SELECT blob_name FROM ingested_file WHERE blob_name = ANY(%s)", (archived,))
        known = {row[0] for row in cur.fetchall()}
    conn.commit()
    pending = [n for n in archived if n not in known]
    pending.sort(key=lambda n: (n.rsplit("/", 1)[-1], n))
    return pending, len(archived)


def _load_one(conn, lake: Lake, feed: str, name: str) -> tuple[str, int]:
    """Charge un fichier. Renvoie ("loaded" ou "rejected", nombre de lignes).

    Trois issues possibles :
      * erreur technique (réseau, base)  -> l'exception remonte, rien n'est inscrit,
                                            le fichier sera retenté à la prochaine exécution ;
      * fichier inexploitable            -> inscrit au manifeste avec le statut "rejected" ;
      * fichier valide                   -> ses lignes ET sa ligne de manifeste sont validées
                                            ensemble (`with conn` = une transaction).
    """
    data = lake.read(name)  # une erreur réseau remonte : le fichier reste en attente
    try:
        doc = decode(data)
        collected_at = collected_at_of(name, doc)
        rows = parse_status(doc, collected_at) if feed == "station_status" else parse_information(doc)
        if not rows:
            raise RejectedFile("aucune station exploitable dans le fichier")
    except RejectedFile as exc:
        # Fichier « poison » : on l'inscrit comme rejeté pour ne pas bloquer la file.
        with conn, conn.cursor() as cur:
            cur.execute(_INSERT_MANIFEST, (name, feed, None, None, "rejected", 0, str(exc)[:500], True))
        log.warning("Fichier rejeté %s : %s", name, exc)
        return "rejected", 0

    with conn, conn.cursor() as cur:  # une transaction par fichier
        if feed == "station_status":
            execute_values(cur, _INSERT_STATUS, [r + (name,) for r in rows], page_size=5000)
        else:
            execute_values(cur, _UPSERT_STATION, [r + (collected_at,) for r in rows], page_size=5000)
        cur.execute(
            _INSERT_MANIFEST,
            (name, feed, collected_at, feed_last_updated(doc), "loaded", len(rows), None,
             feed != "station_status"),  # seuls les relevés alimentent les indicateurs
        )
    return "loaded", len(rows)


def load_pending(conn, lake: Lake, settings: Settings, feed: str, now: dt.datetime | None = None) -> dict:
    """Charge au plus `max_files_per_run` fichiers en attente et renvoie un bilan.

    Le plafond borne la durée d'une exécution : après une longue interruption,
    l'arriéré est vidé en plusieurs passages. `remaining` indique ce qu'il reste.
    `now` n'est fourni que par les tests, pour figer la date du jour.
    """
    now = now or dt.datetime.now(UTC)
    pending, archived = list_pending(conn, lake, feed, now.date(), settings.lookback_days)
    batch = pending[: settings.max_files_per_run]
    stats = {"feed": feed, "archived_seen": archived, "pending_before": len(pending),
             "loaded": 0, "rejected": 0, "rows": 0}
    for name in batch:
        outcome, row_count = _load_one(conn, lake, feed, name)
        stats[outcome] += 1
        stats["rows"] += row_count
    stats["remaining"] = len(pending) - len(batch)
    log.info("Chargement %s", stats)
    return stats
