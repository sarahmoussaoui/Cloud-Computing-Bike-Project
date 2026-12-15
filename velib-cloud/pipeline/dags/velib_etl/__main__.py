"""Outils en ligne de commande (diagnostic et développement local).

Ce fichier est exécuté quand on lance le paquet avec `python -m velib_etl`.
En fonctionnement normal c'est Airflow qui déclenche le chargement, pas cette commande.

    python -m velib_etl backlog     # fichiers archivés / en attente (lecture seule)
    python -m velib_etl run-once    # une passe complète, comme le DAG (dev local)
"""
import json
import logging
import sys

from . import runner


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    command = sys.argv[1] if len(sys.argv) > 1 else "backlog"
    if command == "backlog":
        print(json.dumps(runner.backlog(), indent=2, ensure_ascii=False))
    elif command == "run-once":
        result = [runner.run_load("station_information"), runner.run_load("station_status"),
                  runner.run_indicators()]
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
