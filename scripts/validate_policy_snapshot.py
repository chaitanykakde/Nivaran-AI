"""Validate a supplied V2/V3/V4 folder locally; no database or model calls."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT / "packages/contracts", ROOT / "packages/catalog"):
    sys.path.insert(0, str(folder))

from nivaran_catalog.policy_snapshots import validate_directory


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Folder named V2, V3 or V4")
    args = parser.parse_args(argv)
    try:
        result = validate_directory(args.folder)
    except OSError:
        print(json.dumps({"valid": False, "errors": [{"code": "file_read", "message": "Unable to read the configuration files."}]}))
        return 1
    print(json.dumps({"valid": result.valid, "version": result.version,
                      "checksum": result.snapshot.checksum if result.valid else None,
                      "counts": result.snapshot.counts if result.valid else None,
                      "errors": result.errors()}, indent=2))
    return 0 if result.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
