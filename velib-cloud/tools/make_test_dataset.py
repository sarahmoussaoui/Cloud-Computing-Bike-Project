#!/usr/bin/env python3
"""Fabrique un petit data lake local au résultat connu d'avance.

Il reproduit les cas du jeu rejouable annoncé dans le sujet : une station à zéro
vélo, une minute manquante, un relevé tardif — plus un doublon dans la même
minute, une station fermée, une station sans relevé et un fichier corrompu.

    python tools/make_test_dataset.py ./local-lake            # tout sauf le relevé tardif
    python tools/make_test_dataset.py ./local-lake --late     # ajoute le relevé tardif

Heure simulée : 2026-12-01 de 10:00 à 10:59 UTC (11 h à Paris).
Résultats attendus une fois tout chargé (station : exploitables/60, taux, moyenne) :
    1001 témoin            59/60   0 %      5,03
    1002 souvent à zéro    59/60   25,4 %   2,98   (15 minutes à zéro)
    1003 fermée             0/60   données insuffisantes
    1004 exemple du sujet  12/60   25 %     1,50   (12 exploitables dont 3 à zéro)
    1005 sans relevé        aucun relevé -> état inconnu sur la carte
    1006 valeurs absentes  49/60   0 %      3,00
"""
from __future__ import annotations

import datetime as dt
import gzip
import json
import sys
from pathlib import Path

UTC = dt.timezone.utc
HOUR = dt.datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
MISSING_MINUTE = 37
LATE_MINUTE = 52
STATIONS = {
    1001: ("Témoin - toujours 5 vélos", 48.8566, 2.3522),
    1002: ("Souvent à zéro", 48.8606, 2.3376),
    1003: ("Fermée à la location", 48.8530, 2.3499),
    1004: ("Exemple du sujet (12/60)", 48.8650, 2.3210),
    1005: ("Sans relevé", 48.8700, 2.3600),
    1006: ("Valeurs absentes", 48.8450, 2.3700),
}


def _station(station_id: int, bikes, renting: int, reported: dt.datetime) -> dict:
    """Une station telle qu'elle apparaît dans station_status.json (mêmes champs que Vélib')."""
    return {
        "station_id": station_id,
        "stationCode": str(station_id),
        "num_bikes_available": bikes,
        "numBikesAvailable": bikes,
        "num_bikes_available_types": [{"mechanical": bikes or 0}, {"ebike": 0}],
        "num_docks_available": 20,
        "numDocksAvailable": 20,
        "is_installed": 1,
        "is_returning": 1,
        "is_renting": renting,
        "last_reported": int(reported.timestamp()) - 30,
    }


def status_doc(minute: int, collected_at: dt.datetime, witness_bikes: int = 5) -> dict:
    """Fausse réponse station_status.json pour une minute donnée de l'heure simulée.

    Chaque station illustre une règle :
        1001  toujours ouverte, toujours `witness_bikes` vélos (témoin)
        1002  à zéro vélo de la minute 10 à la minute 24
        1003  toujours fermée à la location (is_renting = 0)
        1004  ouverte les 12 premières minutes seulement, à zéro les 3 premières
        1006  nombre de vélos absent de la minute 40 à la minute 49
    La station 1005 n'y figure jamais : elle n'existe que dans le référentiel.
    """
    stations = [
        _station(1001, witness_bikes, 1, collected_at),
        _station(1002, 0 if 10 <= minute <= 24 else 4, 1, collected_at),
        _station(1003, 6, 0, collected_at),
        _station(1004, (0 if minute <= 2 else 2), 1 if minute <= 11 else 0, collected_at),
        _station(1006, None if 40 <= minute <= 49 else 3, 1, collected_at),
    ]
    return {"lastUpdatedOther": int(collected_at.timestamp()), "ttl": 3600, "data": {"stations": stations}}


def _name(feed: str, ts: dt.datetime) -> str:
    """Nom de fichier selon la convention du lake (l'horodatage de collecte est dans le nom)."""
    return f"{feed}/dt={ts:%Y-%m-%d}/hr={ts:%H}/{feed}_{ts:%Y%m%dT%H%M%SZ}.json.gz"


def _write(root: Path, name: str, payload: bytes) -> None:
    """Écrit un fichier sous <root>/replay/, la zone toujours inspectée par le chargeur."""
    path = root / "replay" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def _gz(doc: dict) -> bytes:
    """Document Python -> JSON compressé en gzip, comme le fait la collecte."""
    return gzip.compress(json.dumps(doc).encode())


def build(root: Path, include_late: bool = False) -> None:
    """Écrit le jeu complet : 1 fichier de référentiel, 58 relevés, 1 doublon, 1 fichier corrompu.

    Les minutes 37 (manquante) et 52 (relevé tardif) ne sont pas écrites ici.
    """
    info_ts = HOUR - dt.timedelta(minutes=15)
    info = {"lastUpdatedOther": int(info_ts.timestamp()), "ttl": 3600, "data": {"stations": [
        {"station_id": sid, "stationCode": str(sid), "name": name, "lat": lat, "lon": lon, "capacity": 25}
        for sid, (name, lat, lon) in STATIONS.items()]}}
    _write(root, _name("station_information", info_ts), _gz(info))

    for minute in range(60):
        if minute in (MISSING_MINUTE, LATE_MINUTE):
            continue
        ts = HOUR + dt.timedelta(minutes=minute, seconds=5)
        _write(root, _name("station_status", ts), _gz(status_doc(minute, ts)))

    # Doublon : un second relevé dans la minute 20 (le plus récent doit l'emporter).
    dup_ts = HOUR + dt.timedelta(minutes=20, seconds=40)
    _write(root, _name("station_status", dup_ts), _gz(status_doc(20, dup_ts, witness_bikes=7)))

    # Fichier corrompu : il doit être rejeté sans bloquer la file.
    bad_ts = HOUR + dt.timedelta(minutes=59, seconds=50)
    _write(root, _name("station_status", bad_ts), b"<html>503 Service Unavailable</html>")

    if include_late:
        add_late(root)


def add_late(root: Path) -> None:
    """Relevé tardif : collecté à 10:52, mais déposé après tous les autres."""
    ts = HOUR + dt.timedelta(minutes=LATE_MINUTE, seconds=5)
    _write(root, _name("station_status", ts), _gz(status_doc(LATE_MINUTE, ts)))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    target = Path(sys.argv[1])
    build(target, include_late="--late" in sys.argv)
    print(f"Jeu de test écrit dans {target}/replay/")
