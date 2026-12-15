"""Connexion à PostgreSQL et verrou de chargement.

Contenu :
    connect()          ouvre une connexion (fuseau UTC) et la referme à la sortie du `with`
    try_loader_lock()  empêche deux chargements du même flux de tourner en même temps
"""
from __future__ import annotations

import contextlib

import psycopg2

from .config import Settings

# Un seul chargeur à la fois par flux, même si deux exécutions se chevauchent.
LOADER_LOCK_NAMESPACE = 8421
_FEED_LOCKS = {"station_information": 1, "station_status": 2}


@contextlib.contextmanager
def connect(settings: Settings):
    """Ouvre une connexion à la base velib, à utiliser avec `with connect(...) as conn:`.

    `-c timezone=UTC` : la session travaille en UTC, donc les regroupements par heure
    ne dépendent pas du fuseau du serveur. La connexion est fermée dans tous les cas,
    même si une erreur survient.
    """
    conn = psycopg2.connect(settings.db_dsn, application_name="velib_etl", options="-c timezone=UTC")
    try:
        yield conn
    finally:
        conn.close()


def try_loader_lock(conn, feed: str) -> bool:
    """Tente de prendre le verrou du flux ; renvoie False si un autre chargeur l'a déjà.

    C'est un verrou « consultatif » PostgreSQL : il ne bloque aucune table, il sert
    seulement de signal entre programmes. Il est lié à la connexion, donc libéré
    automatiquement quand elle se ferme, y compris après un plantage.
    """
    with conn.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s, %s)", (LOADER_LOCK_NAMESPACE, _FEED_LOCKS[feed]))
        locked = cur.fetchone()[0]
    conn.commit()
    return locked
