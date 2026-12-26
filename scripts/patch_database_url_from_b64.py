#!/usr/bin/env python3
"""Patch /opt/nivaran/.env DATABASE_URL from base64 file (no AWS API on host)."""
from __future__ import annotations

import base64
import re
import sys
from pathlib import Path

ENV_PATH = Path("/opt/nivaran/.env")
B64_PATH = Path("/tmp/nivaran_database_url.b64")


def main() -> int:
    line = base64.b64decode(B64_PATH.read_bytes()).decode("utf-8").strip()
    if not line.startswith("DATABASE_URL="):
        print("ERROR: expected DATABASE_URL= line", file=sys.stderr)
        return 1
    if not ENV_PATH.exists():
        print(f"ERROR: {ENV_PATH} missing", file=sys.stderr)
        return 1
    text = ENV_PATH.read_text(encoding="utf-8")
    if re.search(r"^DATABASE_URL=", text, re.MULTILINE):
        text = re.sub(r"^DATABASE_URL=.*", line, text, flags=re.MULTILINE)
    else:
        text = text.rstrip() + "\n" + line + "\n"
    ENV_PATH.write_text(text, encoding="utf-8")
    host = line.split("@", 1)[1].split("/", 1)[0]
    print(f"DATABASE_URL patched -> {host}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())