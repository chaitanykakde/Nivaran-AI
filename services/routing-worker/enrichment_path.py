from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def ensure_paths() -> None:
    for extra in (
        Path(__file__).resolve().parent,
        _ROOT / "services" / "enrichment-worker",
        _ROOT / "packages" / "catalog",
        _ROOT / "packages" / "db",
        _ROOT / "packages" / "contracts",
        _ROOT / "services" / "workers",
    ):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))


ensure_paths()
