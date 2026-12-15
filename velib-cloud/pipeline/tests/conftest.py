"""Configuration de pytest, chargée automatiquement avant les tests de ce dossier.

Les tests importent `velib_etl` (dans pipeline/dags/) et `make_test_dataset` (dans
tools/). Ces dossiers ne sont pas des paquets installés : on les ajoute ici à la
liste des chemins où Python cherche les modules. Sans ce fichier, chaque test
échouerait avec ModuleNotFoundError.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "dags"))
sys.path.insert(0, str(ROOT / "tools"))
