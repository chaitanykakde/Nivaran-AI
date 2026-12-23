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

echo "==> Building + starting containers"
$COMPOSE up -d --build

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
