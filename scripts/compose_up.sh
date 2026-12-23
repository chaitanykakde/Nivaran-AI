#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -f .env ]]; then
  echo "Missing .env — copy .env.example to .env first." >&2
  exit 1
fi

HOST_PG_PORT="${POSTGRES_PORT:-5433}"
if command -v nc >/dev/null 2>&1 && nc -z 127.0.0.1 "$HOST_PG_PORT" >/dev/null 2>&1; then
  echo "Host port ${HOST_PG_PORT} is already in use. Set POSTGRES_PORT to a free port and retry." >&2
  exit 1
fi

docker compose up --build "$@"
