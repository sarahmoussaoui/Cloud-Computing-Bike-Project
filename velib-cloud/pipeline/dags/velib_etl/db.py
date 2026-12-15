from __future__ import annotations

import contextlib

import psycopg2

from .config import Settings

# Un seul chargeur à la fois par flux, même si deux exécutions se chevauchent.
LOADER_LOCK_NAMESPACE = 8421
_FEED_LOCKS = {"station_information": 1, "station_status": 2}


@contextlib.contextmanager
def connect(settings: Settings):
    conn = psycopg2.connect(settings.db_dsn, application_name="velib_etl", options="-c timezone=UTC")
    try:
        yield conn
    finally:
        conn.close()


def try_loader_lock(conn, feed: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s, %s)", (LOADER_LOCK_NAMESPACE, _FEED_LOCKS[feed]))
        locked = cur.fetchone()[0]
    conn.commit()
    return locked
