"""Apply Part 1 DDL plus Component 2/3 forward migrations. Idempotent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from nivaran_db.conn import dsn_from_env, normalize_dsn

SQL_DIR = Path(__file__).resolve().parents[1] / "seed-data" / "sql"


def apply_migrations(dsn: str) -> list[str]:
    import psycopg

    applied: list[str] = []
    kwargs = {}
    if __import__("os").environ.get("PGBOUNCER", "0") == "1":
        kwargs["prepare_threshold"] = None
    with psycopg.connect(dsn, **kwargs) as conn:
        for path in sorted(SQL_DIR.glob("*.sql")):
            if path.name.startswith("99-") or path.name.startswith("._") or path.name.startswith("."):
                continue
            conn.execute(path.read_text(encoding="utf-8"))
            applied.append(path.name)
        conn.commit()
    return applied


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply Nivaran AI SQL migrations")
    parser.add_argument("--database-url", default=None)
    args = parser.parse_args(argv)
    dsn = normalize_dsn(args.database_url) if args.database_url else dsn_from_env()
    applied = apply_migrations(dsn)
    print("Applied:", ", ".join(applied))
    return 0


if __name__ == "__main__":
    sys.exit(main())
