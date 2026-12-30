"""Apply the supplied validated guideline versions in order during a controlled rollout."""
import json
from pathlib import Path
from psycopg.rows import dict_row
from nivaran_catalog.policy_snapshots import validate_directory
from nivaran_db import policy_store
from nivaran_db.conn import connect
from services.tools.policy_runtime import apply_active

ROOT=Path(__file__).resolve().parents[1]
with connect() as db:
    db.row_factory=dict_row
    active=policy_store.current_policy(db)['version']
    applied=[]
    for version in ('V2','V3','V4'):
        if active and int(version[1:])<=int(active[1:]):continue
        checked=validate_directory(ROOT/'packages/catalog/tests/fixtures/policy_updates'/version)
        if not checked.valid:raise RuntimeError('Release guidelines failed validation')
        saved=policy_store.stage_snapshot(db,checked,'release-operator')
        policy_store.activate_snapshot(db,version,saved['checksum'],active,'release-operator')
        outcome=apply_active(db);applied.append({'version':version,'open_cases_updated':outcome['processed']});active=version
    print(json.dumps({'active_policy':active,'applied':applied}))
