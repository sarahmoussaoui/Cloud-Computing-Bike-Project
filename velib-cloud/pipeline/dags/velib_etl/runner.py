"""Points d'entrée appelés par les tâches Airflow et par la ligne de commande."""
from __future__ import annotations

import datetime as dt

from . import indicators, load
from .config import get_settings
from .db import connect, try_loader_lock
from .lake import get_lake


def run_load(feed: str) -> dict:
    settings = get_settings()
    with connect(settings) as conn:
        if not try_loader_lock(conn, feed):
            return {"feed": feed, "skipped": "un autre chargement est en cours"}
        return load.load_pending(conn, get_lake(settings), settings, feed)


def run_indicators() -> dict:
    settings = get_settings()
    with connect(settings) as conn:
        return indicators.recompute_touched_hours(conn)


def run_purge() -> int:
    settings = get_settings()
    with connect(settings) as conn:
        return indicators.purge_old_minutes(conn, settings.retention_days)


def backlog() -> list[dict]:
    """État de la file : archivé dans le lake / déjà chargé / en attente."""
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
