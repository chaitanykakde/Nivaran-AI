#!/usr/bin/env python3
"""Restore /opt/nivaran/.env DATABASE_URL from AWS Secrets Manager (run on EC2)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

ENV_PATH = Path("/opt/nivaran/.env")
SECRET_ID = "nivaran-ai/dev/rds"
REGION = "ap-south-1"


def main() -> int:
    raw = subprocess.check_output(
        [
            "aws",
            "secretsmanager",
            "get-secret-value",
            "--secret-id",
            SECRET_ID,
            "--query",
            "SecretString",
            "--output",
            "text",
            "--region",
            REGION,
        ],
        text=True,
    )
    data = json.loads(raw)
    password = urllib.parse.quote(data["password"], safe="")
    url = (
        f"postgresql+psycopg://{data['username']}:{password}"
        f"@{data['host']}:{data['port']}/{data['dbname']}?sslmode=require"
    )
    if not ENV_PATH.exists():
        print(f"ERROR: {ENV_PATH} missing", file=sys.stderr)
        return 1
    text = ENV_PATH.read_text(encoding="utf-8")
    if re.search(r"^DATABASE_URL=", text, re.MULTILINE):
        text = re.sub(r"^DATABASE_URL=.*", f"DATABASE_URL={url}", text, flags=re.MULTILINE)
    else:
        text = text.rstrip() + f"\nDATABASE_URL={url}\n"
    ENV_PATH.write_text(text, encoding="utf-8")
    print(f"DATABASE_URL restored -> host {data['host']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())