"""Points d'entrée : les fonctions que l'on appelle « de l'extérieur ».

Chaque fonction fait le travail complet d'une étape : lire la configuration, ouvrir
la connexion, appeler le module concerné, refermer. Les tâches Airflow et la ligne de
commande (__main__.py) n'ont ainsi qu'une ligne à écrire.

    run_load(feed)    charge les fichiers en attente d'un flux
    run_indicators()  recalcule les indicateurs horaires
    run_purge()       purge le détail à la minute trop ancien
    backlog()         état de la file d'attente (lecture seule, pour le diagnostic)
"""
from __future__ import annotations

import datetime as dt

from . import indicators, load
from .config import get_settings
from .db import connect, try_loader_lock
from .lake import get_lake


def run_load(feed: str) -> dict:
    """Charge les fichiers en attente du flux (station_status ou station_information).

    Si un autre chargement du même flux est déjà en cours, ne fait rien et le signale.
    """
    settings = get_settings()
    with connect(settings) as conn:
        if not try_loader_lock(conn, feed):
            return {"feed": feed, "skipped": "un autre chargement est en cours"}
        return load.load_pending(conn, get_lake(settings), settings, feed)


def run_indicators() -> dict:
    """Recalcule les indicateurs des heures touchées par les derniers chargements."""
    settings = get_settings()
    with connect(settings) as conn:
        return indicators.recompute_touched_hours(conn)


def run_purge() -> int:
    """Supprime les relevés à la minute plus vieux que RETENTION_DAYS ; renvoie le nombre de lignes."""
    settings = get_settings()
    with connect(settings) as conn:
        return indicators.purge_old_minutes(conn, settings.retention_days)


def backlog() -> list[dict]:
    """État de la file d'attente, par flux. Ne modifie rien.

    Pour chaque flux : nombre de fichiers archivés vus, nombre en attente, plus ancien
    fichier en attente, et heure de collecte du dernier fichier chargé. Sert à suivre
    une reprise sur erreur : « pending » monte pendant la coupure puis retombe à 0.
    """
    settings = get_settings()
    lake = get_lake(settings)
    today = dt.datetime.now(dt.timezone.utc).date()
    out = []
    with connect(settings) as conn:
        for feed in load.FEEDS:
            pending, archived = load.list_pending(conn, lake, feed, today, settings.lookback_days)
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT max(collected_at) FROM ingested_file WHERE feed = %s AND status = 'loaded'",
                    (feed,),
                )
                last = cur.fetchone()[0]
            conn.commit()
            out.append({
                "feed": feed,
                "archived": archived,
                "pending": len(pending),
                "oldest_pending": pending[0].rsplit("/", 1)[-1] if pending else None,
                "last_loaded_collected_at": last.isoformat() if last else None,
            })
    return out
