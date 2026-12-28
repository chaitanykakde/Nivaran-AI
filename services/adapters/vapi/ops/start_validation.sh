#!/usr/bin/env bash
# Run only on the approved existing EC2 host. No existing API/MCP stack is touched.
set -euo pipefail
umask 077
test "$(id -u)" = 0
test -d /opt/nivaran/vapi-staging
image="${1:?supply the reviewed image tag}"
bind_ip="${2:?supply this host private IPv4 address}"
docker image inspect "$image" >/dev/null
for service in nivaran-vapi-adapter nivaran-vapi-intake-stub; do
  if docker container inspect "$service" >/dev/null 2>&1; then
    echo "Vapi container already exists; inspect rather than replace it" >&2
    exit 1
  fi
done
mkdir -p /opt/nivaran/vapi-private
chmod 700 /opt/nivaran/vapi-private
python3 - <<'PY'
from pathlib import Path
import secrets
import os

os.umask(0o077)
path = Path('/opt/nivaran/vapi-private/runtime.env')
if not path.exists():
    # Generated exclusively on the host. Never enters source, SSM output, or this chat.
    values = {
        'VAPI_WEBHOOK_SECRET': secrets.token_urlsafe(48),
        'VAPI_ASSISTANT_ID': 'e65e7e15-ecf0-49d5-8f11-e7464a3e8e4b',
        'VAPI_ORG_ID': '90be9646-d7bb-4f96-92d4-679927edad49',
        'VAPI_NIVARAN_BASE_URL': 'http://127.0.0.1:8003',
        'VAPI_SUBMISSION_ENABLED': '0',
        'VAPI_BACKEND_TIMEOUT_SECONDS': '20',
        'VAPI_SESSION_TTL_SECONDS': '1800',
        'VAPI_IDLE_TTL_SECONDS': '600',
        'VAPI_CONFIRMATION_TTL_SECONDS': '120',
        'VAPI_MAX_SESSIONS': '50',
        'VAPI_MAX_TOOLS_PER_CALL': '128',
    }
    path.write_text(''.join(key + '=' + value + '\n' for key, value in values.items()))
path.chmod(0o600)
print('Private Vapi runtime file ready; submission remains disabled')
PY
docker run -d --name nivaran-vapi-intake-stub --network host --read-only \
  --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true --pids-limit 64 \
  --memory 128m --cpus 0.10 --env VAPI_STUB_ONLY=1 \
  "$image" uvicorn vapi_adapter.stub:create_stub_app --factory \
  --host 127.0.0.1 --port 8003 --workers 1 --no-access-log >/dev/null
docker run -d --name nivaran-vapi-adapter --network host --read-only \
  --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true --pids-limit 64 \
  --memory 192m --cpus 0.25 --env-file /opt/nivaran/vapi-private/runtime.env \
  "$image" uvicorn vapi_adapter.main:app --host "$bind_ip" --port 8002 \
  --workers 1 --no-access-log >/dev/null
for attempt in $(seq 1 30); do
  if curl -fsS --max-time 2 "http://${bind_ip}:8002/health" >/dev/null 2>&1 \
     && curl -fsS --max-time 2 http://127.0.0.1:8003/health >/dev/null 2>&1; then
    curl -fsS --max-time 2 http://127.0.0.1:8003/health
    curl -fsS --max-time 5 http://127.0.0.1:8000/health
    curl -fsS --max-time 5 http://127.0.0.1:8001/health
    printf '\nVapi validation service healthy; no production submission enabled\n'
    exit 0
  fi
  sleep 1
done
echo 'Vapi validation health check failed; inspect only Vapi containers' >&2
exit 1
