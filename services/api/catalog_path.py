"""Put shared packages on sys.path for the intake API process."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
for _pkg in ("catalog", "db", "contracts", "resolution"):
    path = str(_REPO / "packages" / _pkg)
    if path not in sys.path:
        sys.path.insert(0, path)
