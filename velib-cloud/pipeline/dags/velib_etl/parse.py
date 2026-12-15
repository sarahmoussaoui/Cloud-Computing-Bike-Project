"""Lecture d'un fichier brut : des octets archivés vers des lignes prêtes à insérer.

C'est la seule transformation faite AVANT le chargement, et elle est volontairement
minimale : décompresser, lire le JSON, aplatir (une ligne par station), typer les
valeurs et retrouver l'horodatage de collecte. Les règles métier (minute exploitable,
taux, moyenne) sont appliquées plus tard, en SQL (voir indicators.py).

Ce module ne touche ni à la base ni à Azure et n'utilise que la bibliothèque standard :
il se teste seul (pipeline/tests/test_parse.py).

Fonctions principales :
    decode()             octets (gzip ou non) -> document JSON
    collected_at_of()    horodatage de collecte d'origine, lu dans le nom du fichier
    parse_status()       station_status.json      -> lignes de relevés
    parse_information()  station_information.json -> lignes du référentiel des stations
    feed_last_updated()  horodatage global fourni par Vélib' (lastUpdatedOther)

Fonctions utilitaires (préfixe _) :
    _to_dt, _to_int, _bike_types, _stations

RejectedFile : erreur levée quand un fichier est inexploitable. Le chargeur l'attrape
et inscrit le fichier comme « rejeté » au lieu de s'arrêter.
"""
from __future__ import annotations

import datetime as dt
import gzip
import json
import re
from typing import Any

UTC = dt.timezone.utc
_NAME_TS = re.compile(r"(\d{8}T\d{6})Z")
_DOC_TS_KEYS = ("collected_at", "collectedAt", "collection_time", "fetched_at", "ingested_at")


class RejectedFile(Exception):
    """Fichier inexploitable (corrompu, format inattendu) : il est écarté, pas rejoué."""


def decode(data: bytes) -> Any:
    """Octets du fichier -> document JSON (dict Python).

    Les deux premiers octets 1f 8b sont la signature gzip : on décompresse si besoin,
    ce qui permet d'accepter aussi bien des .json.gz que des .json.
    """
    try:
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        return json.loads(data)
    except (OSError, EOFError, ValueError) as exc:
        raise RejectedFile(f"contenu illisible : {exc}") from exc


def _to_dt(value: Any) -> dt.datetime | None:
    """Epoch (s ou ms) ou ISO 8601 -> datetime UTC. None si absent ou invalide."""
    if value is None or isinstance(value, bool):
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
            seconds = float(value)
            if seconds <= 0:
                return None
            if seconds > 1e11:  # millisecondes
                seconds /= 1000
            return dt.datetime.fromtimestamp(seconds, UTC)
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except (ValueError, OverflowError, OSError):
        return None


def collected_at_of(name: str, doc: Any = None) -> dt.datetime:
    """Horodatage de collecte d'ORIGINE : celui du nom du fichier, jamais l'heure de chargement."""
    match = _NAME_TS.search(name.rsplit("/", 1)[-1])
    if match:
        return dt.datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
    if isinstance(doc, dict):  # jeux rejouables qui portent l'horodatage dans le JSON
        for key in _DOC_TS_KEYS:
            found = _to_dt(doc.get(key))
            if found:
                return found
    raise RejectedFile("horodatage de collecte introuvable (nom du fichier ou contenu)")


def _to_int(value: Any) -> int | None:
    """Conversion prudente en entier : None si la valeur est absente ou non numérique."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return int(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _stations(doc: Any) -> list[dict]:
    """Renvoie la liste data.stations du document, ou rejette le fichier si elle manque.

    Accepte aussi un document « enveloppé » (le GBFS rangé sous une clé payload/body/response),
    au cas où un jeu rejouable serait fourni sous cette forme.
    """
    payload = doc
    for key in ("payload", "body", "response"):  # enveloppe éventuelle autour du GBFS
        if isinstance(payload, dict) and "data" not in payload and isinstance(payload.get(key), dict):
            payload = payload[key]
    try:
        stations = payload["data"]["stations"]
    except (KeyError, TypeError) as exc:
        raise RejectedFile("structure GBFS inattendue : data.stations absent") from exc
    if not isinstance(stations, list):
        raise RejectedFile("data.stations n'est pas une liste")
    return [s for s in stations if isinstance(s, dict)]


def feed_last_updated(doc: Any) -> dt.datetime | None:
    """Horodatage de la réponse fourni par Vélib' (lastUpdatedOther), s'il existe."""
    if not isinstance(doc, dict):
        return None
    return _to_dt(doc.get("lastUpdatedOther") or doc.get("last_updated"))


def _bike_types(raw: Any) -> tuple[int | None, int | None]:
    """[{"mechanical": 1}, {"ebike": 6}] -> (1, 6)."""
    merged: dict[str, Any] = {}
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                merged.update(item)
    elif isinstance(raw, dict):
        merged = raw
    return _to_int(merged.get("mechanical")), _to_int(merged.get("ebike"))


def parse_status(doc: Any, collected_at: dt.datetime) -> list[tuple]:
    """Une ligne par station, rattachée à la minute de collecte.

    Les valeurs absentes restent NULL : c'est le calcul des indicateurs qui
    décide si la minute est exploitable, pas le chargement.
    """
    minute_ts = collected_at.replace(second=0, microsecond=0)
    rows: dict[int, tuple] = {}
    for st in _stations(doc):
        station_id = _to_int(st.get("station_id"))
        if station_id is None:
            continue
        bikes = _to_int(st.get("num_bikes_available"))
        if bikes is None:
            bikes = _to_int(st.get("numBikesAvailable"))
        docks = _to_int(st.get("num_docks_available"))
        if docks is None:
            docks = _to_int(st.get("numDocksAvailable"))
        mechanical, ebike = _bike_types(st.get("num_bikes_available_types"))
        rows[station_id] = (
            station_id,
            minute_ts,
            collected_at,
            _to_dt(st.get("last_reported")),
            bikes,
            mechanical,
            ebike,
            docks,
            _to_int(st.get("is_installed")),
            _to_int(st.get("is_renting")),
            _to_int(st.get("is_returning")),
        )
    return list(rows.values())


def parse_information(doc: Any) -> list[tuple]:
    """station_information.json -> une ligne par station (identifiant, code, nom, lat, lon, capacité).

    Une station sans identifiant ou sans coordonnées valides est ignorée : on ne
    pourrait pas la placer sur la carte.
    """
    rows: dict[int, tuple] = {}
    for st in _stations(doc):
        station_id = _to_int(st.get("station_id"))
        try:
            lat, lon = float(st["lat"]), float(st["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if station_id is None:
            continue
        code = st.get("stationCode")
        rows[station_id] = (
            station_id,
            str(code) if code is not None else None,
            str(st.get("name") or f"Station {station_id}"),
            lat,
            lon,
            _to_int(st.get("capacity")),
        )
    return list(rows.values())
