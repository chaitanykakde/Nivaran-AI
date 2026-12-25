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

# Fail fast on missing required vars (prevents the worker crash-loop seen when the
# queue URL is absent). The worker reads SQS_GRIEVANCE_SUBMITTED_URL specifically.
for v in DATABASE_URL SQS_GRIEVANCE_SUBMITTED_URL; do
  if ! grep -q "^${v}=." "${APP_DIR}/.env"; then
    echo "ERROR: ${v} is missing/empty in ${APP_DIR}/.env" >&2
    exit 1
  fi
done

echo "==> Building + starting containers"
$COMPOSE up -d --build

echo "==> Waiting for API container"
for _ in $(seq 1 40); do
  if $COMPOSE exec -T api python -c "print('api-up')" >/dev/null 2>&1; then break; fi
  sleep 3
done

echo "==> Applying DB migrations + idempotent seed"
$COMPOSE exec -T api python packages/db/migrate.py
$COMPOSE exec -T api python packages/seed-data/seed.py

echo "==> Waiting for API health"
ok=0
for _ in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then ok=1; break; fi
  sleep 3
done

echo "==> Container status"
$COMPOSE ps
if [ "$ok" -ne 1 ]; then
  echo "ERROR: API did not become healthy" >&2
  $COMPOSE logs --tail=50 api >&2 || true
  exit 1
fi
echo "==> Health:"
curl -fsS http://127.0.0.1:8000/health
echo
echo "Deploy OK"
