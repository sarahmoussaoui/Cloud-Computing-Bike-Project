"""Tests de bout en bout : lake local -> chargement -> indicateurs, sur un vrai PostgreSQL.

Principe : on fabrique un petit lake dont on connaît les bonnes réponses
(tools/make_test_dataset.py), on fait tourner le vrai code dessus, puis on compare
le contenu de la base aux valeurs attendues.

    test_indicators_resume_late_reading_and_idempotence
        chargement en deux passages, valeurs des indicateurs (dont l'exemple du sujet :
        12 minutes exploitables, 3 à zéro -> 25 %), relance sans effet, relevé tardif
        qui corrige son heure de collecte, doublon dans une minute, états de la carte.
    test_crash_between_load_and_indicators_is_recovered
        arrêt simulé entre le chargement et le calcul : le passage suivant rattrape.

Les tests sont ignorés si la variable TEST_DB_DSN n'est pas définie. Attention : ils
suppriment et recréent les tables, à lancer sur une base jetable uniquement.

    TEST_DB_DSN=postgresql://user:pwd@localhost/velib_test pytest pipeline/tests
"""
import datetime as dt
import os
from decimal import Decimal
from pathlib import Path

import psycopg2
import pytest

import make_test_dataset as ds
from velib_etl import indicators, load
from velib_etl.config import Settings
from velib_etl.lake import LocalLake

DSN = os.environ.get("TEST_DB_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DB_DSN non défini")
SCHEMA = Path(__file__).resolve().parents[2] / "db" / "schema.sql"
NOW = dt.datetime(2026, 12, 1, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture()
def conn():
    """Connexion à une base remise à neuf : tables supprimées puis recréées depuis db/schema.sql."""
    connection = psycopg2.connect(DSN, options="-c timezone=UTC")
    with connection, connection.cursor() as cur:
        cur.execute("DROP VIEW IF EXISTS station_latest; DROP TABLE IF EXISTS "
                    "ingested_file, station, station_status_minute, station_hourly")
        cur.execute(SCHEMA.read_text())
    yield connection
    connection.close()


def settings(root, max_files=200):
    """Paramètres de test : lake local dans `root`, fenêtre de recherche d'un jour."""
    return Settings(db_dsn=DSN, lake_backend="local", lake_connection_string=None,
                    lake_account_url=None, lake_container="", lake_local_dir=str(root),
                    lookback_days=1, max_files_per_run=max_files, retention_days=0)


def run_all(conn, root, max_files=200):
    """Un passage complet, comme le fera le DAG : référentiel, relevés, puis indicateurs."""
    cfg, lake = settings(root, max_files), LocalLake(root)
    info = load.load_pending(conn, lake, cfg, "station_information", NOW)
    status = load.load_pending(conn, lake, cfg, "station_status", NOW)
    return info, status, indicators.recompute_touched_hours(conn)


def hourly(conn):
    """Contenu de station_hourly sous la forme {station_id: (exploitables, à zéro, taux, moyenne, heure)}."""
    with conn.cursor() as cur:
        cur.execute("SELECT station_id, usable_minutes, zero_minutes, zero_rate, avg_bikes, hour_ts "
                    "FROM station_hourly")
        rows = {r[0]: r[1:] for r in cur.fetchall()}
    conn.commit()
    return rows


def test_indicators_resume_late_reading_and_idempotence(conn, tmp_path):
    ds.build(tmp_path)

    # 1. Première passe limitée à 20 fichiers : l'arriéré se vide en plusieurs passes.
    _, status, _ = run_all(conn, tmp_path, max_files=20)
    assert status["loaded"] == 20 and status["remaining"] == 40
    _, status, _ = run_all(conn, tmp_path)
    assert status["loaded"] == 39 and status["rejected"] == 1 and status["remaining"] == 0

    h = hourly(conn)
    # Minute 37 manquante et minute 52 pas encore arrivée : 58 minutes exploitables.
    assert h[1001][0] == 58
    assert all(r[4] == ds.HOUR for r in h.values())           # heure de COLLECTE
    # Exemple du sujet : 12 minutes exploitables dont 3 à zéro -> 25 %, couverture 12/60.
    assert h[1004][:3] == (12, 3, Decimal("0.25"))
    assert h[1004][3] == Decimal("1.5")
    # Station fermée : aucune minute exploitable -> « données insuffisantes ».
    assert h[1003][0] == 0 and h[1003][2] is None and h[1003][3] is None
    # Valeurs absentes pendant 10 minutes.
    assert h[1006][0] == 48 and h[1006][1] == 0

    # 2. Relancer sans nouveau fichier ne change rien (idempotence).
    _, status, agg = run_all(conn, tmp_path)
    assert status["loaded"] == 0 and status["pending_before"] == 0 and agg["files"] == 0
    assert hourly(conn) == h

    # 3. Relevé tardif : déposé bien après, il corrige l'heure 10 h, pas l'heure du chargement.
    ds.add_late(tmp_path)
    _, status, agg = run_all(conn, tmp_path)
    assert status["loaded"] == 1 and agg["hours"] == 1
    h = hourly(conn)
    assert h[1001][0] == 59 and h[1001][1] == 0
    # Doublon minute 20 : une seule observation, la plus récente (7 vélos).
    assert round(h[1001][3], 4) == Decimal("5.0339")
    assert h[1002][:2] == (59, 15)
    assert round(h[1002][2], 4) == Decimal("0.2542")
    assert h[1006][0] == 49

    with conn.cursor() as cur:
        cur.execute("SELECT count(*), count(DISTINCT (station_id, minute_ts)) FROM station_status_minute")
        total, distinct = cur.fetchone()
        assert total == distinct == 59 * 5
        cur.execute("SELECT status, count(*) FROM ingested_file WHERE feed = 'station_status' GROUP BY 1")
        assert dict(cur.fetchall()) == {"loaded": 60, "rejected": 1}
        # Carte : les états du dernier relevé (10:59).
        cur.execute("SELECT station_id, state FROM station_latest")
        assert dict(cur.fetchall()) == {1001: "available", 1002: "available", 1003: "closed",
                                        1004: "closed", 1005: "unknown", 1006: "available"}
    conn.commit()


def test_crash_between_load_and_indicators_is_recovered(conn, tmp_path):
    ds.build(tmp_path)
    cfg, lake = settings(tmp_path), LocalLake(tmp_path)
    load.load_pending(conn, lake, cfg, "station_status", NOW)
    # Arrêt simulé ici : les fichiers sont chargés mais les indicateurs non calculés.
    assert hourly(conn) == {}
    agg = indicators.recompute_touched_hours(conn)   # la passe suivante rattrape
    assert agg["files"] == 59 and hourly(conn)[1004][0] == 12
