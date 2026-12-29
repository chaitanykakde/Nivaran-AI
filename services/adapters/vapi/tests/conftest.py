import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
for path in (ROOT / "services/adapters/vapi", ROOT / "packages/contracts", ROOT / "packages/catalog"):
    sys.path.insert(0, str(path))
