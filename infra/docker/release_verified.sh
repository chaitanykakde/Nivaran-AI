#!/usr/bin/env bash
# Run on the existing EC2 host from an exact, tested release archive.
# Never reseed an existing catalog. The deployed source/secrets stay intact.
set -euo pipefail
umask 077
RELEASE_DIR=$(cd "$(dirname "$0")/../.." && pwd)
: "${RELEASE_SHA:?Set the exact tested commit}"
IMAGE="nivaran-backend:release-${RELEASE_SHA:0:12}"
ROOT=/opt/nivaran
BASE="$ROOT/infra/docker/compose.ec2.yml"
OVERRIDE="$RELEASE_DIR/release.compose.yml"
PREVIOUS="$RELEASE_DIR/previous-images.json"
export ROOT IMAGE RELEASE_SHA OVERRIDE PREVIOUS
python3 - <<'PY'
import json,os,subprocess
from pathlib import Path
services=['api','worker','routing','outbox','reembed','sla','resolution','planner','judge']
previous={}
for line in subprocess.check_output(['docker','ps','--format','{{.ID}}'],text=True).splitlines():
 data=json.loads(subprocess.check_output(['docker','inspect',line],text=True))[0]
 name=data['Config'].get('Labels',{}).get('com.docker.compose.service')
 if name in services:previous[name]=data['Config']['Image']
Path(os.environ['PREVIOUS']).write_text(json.dumps(previous))
flags={key:'1' for key in ['NIVARAN_POLICY_RUNTIME','NIVARAN_POLICY_UPDATES','NIVARAN_ESCALATION','NIVARAN_DURABLE_INTAKE','NIVARAN_WORKFLOW_REVIEW','NIVARAN_INCIDENT_DESKS','NIVARAN_AGENT_WORKFLOW']}
flags['NIVARAN_RELEASE_SHA']=os.environ['RELEASE_SHA']
Path(os.environ['OVERRIDE']).write_text(json.dumps({'services':{name:{'image':os.environ['IMAGE'],'environment':flags} for name in services}}))
PY

# Keep complete diagnostics on the host and print bounded, credential-redacted failures.
checked() {
  local label="$1" logfile="$2"
  shift 2
  if "$@" > "$logfile" 2>&1; then
    return 0
  fi
  echo "$label failed; live services have not been changed." >&2
  python3 - "$logfile" <<'SAFELOG'
import re,sys
from pathlib import Path
text='\n'.join(Path(sys.argv[1]).read_text(errors='replace').splitlines()[-45:])
text=re.sub(r"postgresql(?:\+psycopg)?://[^@\s]+@",'postgresql://[redacted]@',text)
text=re.sub(r"(?i)(password\s*=\s*)(?:'[^']*'|\"[^\"]*\"|[^\s]+)",r'\1[redacted]',text)
print(text)
SAFELOG
  return 1
}

echo 'Building exact release image; current services remain running.'
checked "Image build" "$RELEASE_DIR/build.log" docker build --label "org.opencontainers.image.revision=$RELEASE_SHA" -t "$IMAGE" "$RELEASE_DIR"
echo 'Checking image in a disposable database schema.'
checked "Image database verification" "$RELEASE_DIR/image-check.log" docker run --rm --env-file "$ROOT/.env" -e PGBOUNCER=0 -e NIVARAN_ALLOW_RELEASE_VERIFY=1 \
  "$IMAGE" python scripts/verify_release_image.py
cat "$RELEASE_DIR/image-check.log"

echo 'Checking HTTP policy shifts and real worker workflows in a disposable schema; live models disabled.'
checked "Workflow acceptance" "$RELEASE_DIR/workflow-check.log" docker run --rm --env-file "$ROOT/.env" -e PGBOUNCER=0 -e NIVARAN_ALLOW_REMOTE_ACCEPTANCE=1 \
  "$IMAGE" python scripts/verify_policy_workflows.py --remote-disposable-schema --skip-browser \
  --output /tmp/nivaran-release-acceptance
cat "$RELEASE_DIR/workflow-check.log"

COMPOSE=(docker compose -f "$BASE" -f "$OVERRIDE" --profile incident-agents)
echo 'Pausing application workers for the schema and policy transition.'
"${COMPOSE[@]}" stop api worker routing outbox reembed sla resolution planner judge

echo 'Applying additive migrations without legacy seed/backfill.'
docker run --rm --env-file "$ROOT/.env" -e PGBOUNCER=0 "$IMAGE" python packages/db/migrate.py
# Keep read-only dashboard permissions current for the newly added tables.
docker run --rm --env-file "$ROOT/.env" -e PGBOUNCER=0 "$IMAGE" python scripts/grant_readonly_tables.py

echo 'Applying validated V2/V3/V4 policy snapshots atomically.'
docker run --rm --env-file "$ROOT/.env" -e PGBOUNCER=0 -e NIVARAN_POLICY_RUNTIME=1 \
  -e NIVARAN_ESCALATION=1 -e NIVARAN_DURABLE_INTAKE=1 -e NIVARAN_WORKFLOW_REVIEW=1 \
  "$IMAGE" python scripts/apply_release_policies.py

"${COMPOSE[@]}" up -d --no-build api worker routing outbox reembed sla resolution planner judge
ready=0
for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health | python3 -c 'import json,os,sys; x=json.load(sys.stdin);sys.exit(x.get("build")!=os.environ["RELEASE_SHA"])'; then ready=1;break;fi
  sleep 2
done
if [ "$ready" != 1 ]; then
  echo 'Release health check failed. Preserve the active policy and investigate before publishing clients.' >&2
  exit 1
fi
printf '%s\n' "$RELEASE_SHA" > "$ROOT/current-release-sha"
printf '%s\n' "$OVERRIDE" > "$ROOT/current-release-compose"
echo 'Backend release healthy.'
