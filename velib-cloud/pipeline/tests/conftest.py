import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "dags"))
sys.path.insert(0, str(ROOT / "tools"))
