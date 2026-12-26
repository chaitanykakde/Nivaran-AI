"""Write compose runtime env: apps talk to PgBouncer; keep RDS URL for the pooler."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlparse

ROOT = Path("/opt/nivaran")
SRC = ROOT / ".env"
DST = ROOT / ".env.docker"
PG = ROOT / ".env.pgbouncer"


def parse_env(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.strip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        out[key] = value
    return out


def main() -> None:
    vals = parse_env(SRC.read_text(encoding="utf-8"))
    raw = vals["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    parsed = urlparse(raw)
    user = quote(unquote(parsed.username or ""), safe="")
    password = quote(unquote(parsed.password or ""), safe="")
    db = (parsed.path or "/nivaran").lstrip("/")
    # PgBouncer does not speak TLS to app containers. Never copy RDS sslmode=require
    # onto the in-compose DATABASE_URL or every query fails with "SSL was required".
    query_pairs = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if k.lower() != "sslmode"]
    query_pairs.append(("sslmode", "disable"))
    query = f"?{urlencode(query_pairs)}"
    docker_url = f"postgresql://{user}:{password}@pgbouncer:6432/{db}{query}"
    route_ready = vals.get("SQS_ROUTE_READY_URL") or ""
    lines = [
        f"RDS_DATABASE_URL={raw}",
        f"DATABASE_URL={docker_url}",
        "PGBOUNCER=1",
        "REDIS_URL=redis://redis:6379/0",
        "EMBEDDING_PROVIDER=gemini",
        "EMBEDDING_REQUIRE_NEURAL=1",
        "EMBEDDING_TIMEOUT_SECONDS=3",
        "EMBEDDING_VERSION=gemini-embedding-001-v1",
        "RAG_SIMILARITY_FLOOR=0.72",
        "LLM_PROVIDER=deepseek",
        "NIVARAN_USE_AGENT=1",
        "DEEPSEEK_BASE_URL=https://api-cdn.thehive.ai/api/v3",
        "DEEPSEEK_MODEL=deepseek-ai/deepseek-v4.1-flash-1214",
    ]
    if route_ready:
        lines.append(f"SQS_ROUTE_READY_URL={route_ready}")
    if vals.get("SUPERADMIN_DATABASE_URL"):
        # Read-only role authenticates directly to RDS; PgBouncer userlist is the app user.
        sa = vals["SUPERADMIN_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
        lines.append(f"SUPERADMIN_DATABASE_URL={sa}")
    DST.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # edoburu/pgbouncer must receive decoded credentials; apps get a URL-encoded DSN.
    PG.write_text(
        "\n".join(
            [
                f"DB_USER={unquote(parsed.username or '')}",
                f"DB_PASSWORD={unquote(parsed.password or '')}",
                f"DB_HOST={parsed.hostname}",
                f"DB_PORT={parsed.port or 5432}",
                f"DB_NAME={db}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    print("wrote", DST, PG)


if __name__ == "__main__":
    main()
