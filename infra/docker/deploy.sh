#!/usr/bin/env bash
# Repeatable deploy helper. Runs ON the EC2 host (installed at /opt/nivaran/deploy.sh).
# Assumes the repo is synced to /opt/nivaran and /opt/nivaran/.env exists.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/nivaran}"
COMPOSE="docker compose -f ${APP_DIR}/infra/docker/compose.ec2.yml"

cd "$APP_DIR"
if [ ! -f "${APP_DIR}/.env" ]; then
  echo "ERROR: ${APP_DIR}/.env is missing (runtime secrets/config)." >&2
  exit 1
fi

for v in DATABASE_URL SQS_GRIEVANCE_SUBMITTED_URL; do
  if ! grep -q "^${v}=." "${APP_DIR}/.env"; then
    echo "ERROR: ${v} is missing/empty in ${APP_DIR}/.env" >&2
    exit 1
  fi
done

if ! swapon --show | grep -q .; then
  echo "==> Creating 2G swap for Redis/PgBouncer on t3.micro"
  sudo fallocate -l 2G /swapfile || sudo dd if=/dev/zero of=/swapfile bs=1M count=2048
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
fi

echo "==> Writing PgBouncer/Redis/neural runtime env"
python3 "${APP_DIR}/infra/docker/write_runtime_env.py"

echo "==> Stopping app containers to free RAM for the image build"
$COMPOSE stop api worker routing outbox reembed sla resolution planner judge || true

echo "==> Building image"
$COMPOSE build api

echo "==> Starting Redis + PgBouncer"
$COMPOSE up -d redis pgbouncer

echo "==> Applying additive DB migrations (DDL bypasses transaction pool)"
RDS_URL=$(grep '^DATABASE_URL=' "${APP_DIR}/.env" | cut -d= -f2-)
docker run --rm --env-file "${APP_DIR}/.env" -e DATABASE_URL="$RDS_URL" -e PGBOUNCER=0 \
  nivaran-backend:latest python packages/db/migrate.py
if [ "${SEED_EMPTY_DATABASE:-0}" = "1" ]; then
  docker run --rm --env-file "${APP_DIR}/.env" -e DATABASE_URL="$RDS_URL" -e PGBOUNCER=0 \
    nivaran-backend:latest python scripts/seed_empty_database.py
fi

echo "==> Ensuring Super Admin read-only DB role"
docker run --rm --user root --env-file "${APP_DIR}/.env" -e RDS_DATABASE_URL="$RDS_URL" -v "${APP_DIR}:/opt/nivaran" \
  nivaran-backend:latest python infra/docker/ensure_readonly_role.py
python3 "${APP_DIR}/infra/docker/write_runtime_env.py"

echo "==> Neural embedding backfill (missing/non-gemini rows only; set FORCE_EMBED_BACKFILL=1 to rewrite)"
BACKFILL_ARGS=(--batch-size 20 --sleep 0.05 --tables grievances)
if [ "${FORCE_EMBED_BACKFILL:-0}" = "1" ]; then
  BACKFILL_ARGS+=(--force)
fi
docker run --rm --env-file "${APP_DIR}/.env" --env-file "${APP_DIR}/.env.docker" \
  -e DATABASE_URL="$RDS_URL" -e PGBOUNCER=0 -e EMBEDDING_PROVIDER=gemini -e EMBEDDING_REQUIRE_NEURAL=1 \
  nivaran-backend:latest python services/workers/backfill_embeddings.py "${BACKFILL_ARGS[@]}"

echo "==> Starting API + workers"
$COMPOSE up -d --build

echo "==> Waiting for API health"
ok=0
for _ in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then ok=1; break; fi
  sleep 3
done

echo "==> Runtime checks"
$COMPOSE ps
docker exec nivaran-redis redis-cli ping
docker exec nivaran-pgbouncer pgbouncer --version || true
if [ "$ok" -ne 1 ]; then
  echo "ERROR: API did not become healthy" >&2
  $COMPOSE logs --tail=80 api pgbouncer >&2 || true
  exit 1
fi
echo "==> Health:"
curl -fsS http://127.0.0.1:8000/health
echo
echo "Deploy OK"
