"""Repository paths shared by the service, the offline tools and the tests."""

from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

JsonDict = dict[str, Any]
