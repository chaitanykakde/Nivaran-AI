"""Create the Super Admin read-only DB role. Password stays in /opt/nivaran/.env."""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from urllib.parse import quote, urlparse

import psycopg

ROOT = Path("/opt/nivaran")
ENV = ROOT / ".env"
ROLE = "nivaran_readonly"


def parse_env(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.strip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        out[key] = value
    return out


def main() -> None:
    text = ENV.read_text(encoding="utf-8")
    vals = parse_env(text)
    dsn = (os.environ.get("RDS_DATABASE_URL") or vals["DATABASE_URL"]).replace(
        "postgresql+psycopg://", "postgresql://"
    )
    password = vals.get("SUPERADMIN_DB_PASSWORD") or secrets.token_urlsafe(24)
    with psycopg.connect(dsn, connect_timeout=15) as conn:
        conn.execute(
            f"""
            DO $$
            BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROLE}') THEN
                CREATE ROLE {ROLE} LOGIN PASSWORD '{password.replace("'", "''")}';
              ELSE
                ALTER ROLE {ROLE} LOGIN PASSWORD '{password.replace("'", "''")}';
              END IF;
            END
            $$;
            """
        )
        db = urlparse(dsn).path.lstrip("/") or "nivaran"
        conn.execute(f"GRANT CONNECT ON DATABASE {db} TO {ROLE}")
        conn.execute(f"GRANT USAGE ON SCHEMA public TO {ROLE}")
        conn.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {ROLE}")
        conn.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO {ROLE}")
        conn.execute(f"ALTER ROLE {ROLE} SET default_transaction_read_only = on")
        conn.commit()
    parsed = urlparse(dsn)
    host = parsed.hostname
    port = parsed.port or 5432
    db = (parsed.path or "/nivaran").lstrip("/")
    readonly_url = f"postgresql://{ROLE}:{quote(password, safe='')}@{host}:{port}/{db}"
    lines = [ln for ln in text.splitlines() if not ln.startswith("SUPERADMIN_DB_PASSWORD=") and not ln.startswith("SUPERADMIN_DATABASE_URL=")]
    lines.append(f"SUPERADMIN_DB_PASSWORD={password}")
    lines.append(f"SUPERADMIN_DATABASE_URL={readonly_url}")
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("readonly role ready")


if __name__ == "__main__":
    main()
