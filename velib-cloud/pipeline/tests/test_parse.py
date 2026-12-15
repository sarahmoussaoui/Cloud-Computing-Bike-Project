"""Tests unitaires de velib_etl/parse.py : aucun besoin de base de données ni d'Azure.

Chaque test vérifie une règle de lecture des fichiers bruts :
    test_collected_at_comes_from_the_file_name           l'horodatage de collecte vient du nom
    test_collected_at_falls_back_to_document_then_rejects  sinon du JSON, sinon le fichier est rejeté
    test_decode_handles_gzip_plain_and_garbage           gzip, JSON simple et contenu illisible
    test_parse_status_real_velib_shape                   format réel de Vélib', valeurs absentes
    test_unexpected_structure_is_rejected                structure inattendue -> rejet

Lancer : pytest pipeline/tests/test_parse.py
"""
import datetime as dt
import gzip
import json

import pytest

from velib_etl import parse

UTC = dt.timezone.utc


def test_collected_at_comes_from_the_file_name():
    name = "station_status/dt=2026-12-14/hr=17/station_status_20261214T175003Z.json.gz"
    assert parse.collected_at_of(name) == dt.datetime(2026, 12, 14, 17, 50, 3, tzinfo=UTC)


def test_collected_at_falls_back_to_document_then_rejects():
    assert parse.collected_at_of("x.json", {"collected_at": "2026-12-01T10:00:05Z"}).minute == 0
    with pytest.raises(parse.RejectedFile):
        parse.collected_at_of("x.json", {})


def test_decode_handles_gzip_plain_and_garbage():
    doc = {"data": {"stations": []}}
    assert parse.decode(gzip.compress(json.dumps(doc).encode())) == doc
    assert parse.decode(json.dumps(doc).encode()) == doc
    with pytest.raises(parse.RejectedFile):
        parse.decode(b"<html>oops</html>")


def test_parse_status_real_velib_shape():
    collected = dt.datetime(2026, 12, 14, 17, 50, 3, tzinfo=UTC)
    doc = {"lastUpdatedOther": 1797157575, "ttl": 3600, "data": {"stations": [
        {"station_id": 213688169, "num_bikes_available": 7, "numBikesAvailable": 7,
         "num_bikes_available_types": [{"mechanical": 1}, {"ebike": 6}],
         "num_docks_available": 28, "numDocksAvailable": 28, "is_installed": 1,
         "is_returning": 1, "is_renting": 1, "last_reported": 1797157575,
         "stationCode": "16107", "station_opening_hours": None},
        {"station_id": 19179944124, "is_renting": 1},          # nombre de vélos absent
        {"stationCode": "sans identifiant"},
    ]}}
    rows = parse.parse_status(doc, collected)
    assert len(rows) == 2
    first = rows[0]
    assert first[0] == 213688169
    assert first[1] == dt.datetime(2026, 12, 14, 17, 50, tzinfo=UTC)   # minute de collecte
    assert first[2] == collected
    assert first[3] == dt.datetime.fromtimestamp(1797157575, UTC)      # last_reported Vélib'
    assert first[4:8] == (7, 1, 6, 28)
    assert rows[1][4] is None and rows[1][3] is None
    assert parse.feed_last_updated(doc) == dt.datetime.fromtimestamp(1797157575, UTC)


def test_unexpected_structure_is_rejected():
    with pytest.raises(parse.RejectedFile):
        parse.parse_status({"error": "nope"}, dt.datetime.now(UTC))
