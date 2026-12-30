"""Transactional PostgreSQL snapshot registry. Callers own the transaction.

Import never changes the active pointer. Activation changes the pointer, immutable
audit event and durable application job together, without creating cases/orders.
"""
from __future__ import annotations

from uuid import uuid4

from psycopg.types.json import Jsonb


class PolicyConflict(ValueError):
    """A stale activation, content mismatch or out-of-order version."""


class PolicyNotFound(LookupError):
    pass


def stage_snapshot(db, validation, actor: str) -> dict:
    """Persist a validated candidate or safe rejection report; never partial files."""
    import_id = uuid4()
    outcome = "REJECTED"
    errors = validation.errors()
    checksum = None
    if validation.valid:
        snapshot = validation.snapshot
        checksum = snapshot.checksum
        db.execute(
            """INSERT INTO policy_versions(version,checksum,document,counts,created_by)
               VALUES (%s,%s,%s,%s,%s) ON CONFLICT (version) DO NOTHING""",
            (snapshot.version, checksum, Jsonb(snapshot.document), Jsonb(snapshot.counts), actor),
        )
        existing = db.execute("SELECT checksum FROM policy_versions WHERE version=%s", (snapshot.version,)).fetchone()
        outcome = "VALIDATED" if existing["checksum"] == checksum else "CONFLICT"
        if outcome == "CONFLICT":
            errors = [{"file": "snapshot", "row": None, "field": "version", "code": "version_content_conflict",
                       "message": "This version already exists with different configuration; immutable snapshots cannot be replaced."}]
    db.execute(
        """INSERT INTO policy_import_runs(import_id,version,requested_by,outcome,checksum,issues)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (import_id, validation.version, actor, outcome, checksum, Jsonb(errors)),
    )
    return {"import_id": str(import_id), "version": validation.version, "outcome": outcome,
            "checksum": checksum, "errors": errors,
            "counts": validation.snapshot.counts if validation.valid else None}


def get_snapshot(db, version: str) -> dict:
    row = db.execute("SELECT * FROM policy_versions WHERE version=%s", (version,)).fetchone()
    if not row:
        raise PolicyNotFound("Validated policy snapshot not found.")
    return dict(row)


def current_policy(db) -> dict:
    # One SQL statement means the pointer and its complete snapshot agree.
    row = db.execute(
        """SELECT a.version,a.generation,a.activation_id,v.checksum,v.document,v.counts,
                  j.status AS application_status
           FROM policy_active a LEFT JOIN policy_versions v ON v.version=a.version
           LEFT JOIN policy_application_jobs j ON j.activation_id=a.activation_id
           WHERE a.singleton=true"""
    ).fetchone()
    if row is None:
        raise RuntimeError("Policy registry migration has not initialized the active pointer.")
    return {**dict(row), "legacy_catalog": row["version"] is None}


def activate_snapshot(db, version: str, checksum: str, expected_active_version: str | None, actor: str) -> dict:
    # Singleton row serializes concurrent activations in every API process.
    state = db.execute("SELECT * FROM policy_active WHERE singleton=true FOR UPDATE").fetchone()
    if state is None:
        raise RuntimeError("Policy registry migration has not initialized the active pointer.")
    snapshot = get_snapshot(db, version)
    if snapshot["checksum"] != checksum:
        raise PolicyConflict("Snapshot checksum does not match the reviewed candidate.")
    if state["version"] == version:
        # Retrying the same request after a lost response returns the original event.
        return {"activated": False, "already_active": True, **current_policy(db)}
    if state["version"] != expected_active_version:
        raise PolicyConflict("Active policy changed; refresh the preview before activating.")
    from nivaran_catalog.policy_snapshots import next_policy_version
    if version != next_policy_version(state["version"]):
        raise PolicyConflict("Activate only the next version after the current policy.")
    activation_id = uuid4()
    generation = state["generation"] + 1
    db.execute(
        """INSERT INTO policy_activations(activation_id,version,previous_version,generation,requested_by)
           VALUES (%s,%s,%s,%s,%s)""",
        (activation_id, version, state["version"], generation, actor),
    )
    db.execute(
        """INSERT INTO policy_application_jobs(activation_id) VALUES (%s)""", (activation_id,),
    )
    db.execute(
        """UPDATE policy_active SET version=%s,generation=%s,activation_id=%s WHERE singleton=true""",
        (version, generation, activation_id),
    )
    return {"activated": True, "already_active": False, **current_policy(db)}


def history(db, limit: int = 50) -> dict:
    limit = max(1, min(limit, 100))
    versions = db.execute(
        """SELECT v.version,v.checksum,v.counts,v.created_by,v.created_at,
                  a.activation_id,a.previous_version,a.generation,a.created_at AS activated_at,
                  j.status AS application_status
           FROM policy_versions v LEFT JOIN policy_activations a ON a.version=v.version
           LEFT JOIN policy_application_jobs j ON j.activation_id=a.activation_id ORDER BY substring(v.version from 2)::int"""
    ).fetchall()
    imports = db.execute("SELECT * FROM policy_import_runs ORDER BY created_at DESC,import_id LIMIT %s", (limit,)).fetchall()
    return {"versions": [dict(row) for row in versions], "imports": [dict(row) for row in imports]}


def preview_snapshot(db, version: str) -> dict:
    candidate = get_snapshot(db, version)
    active = current_policy(db)
    baseline = active["document"]
    if baseline is None:
        # Read actual existing configuration, not an assumed bundled V1 copy.
        master = [dict(row) for row in db.execute("SELECT * FROM category_master").fetchall()]
        for row in master:
            row.setdefault("required_fields", [])
            row.setdefault("evidence_mode", "original")
            row.setdefault("escalation_hours", [24, 12])
        directory = [dict(row) for row in db.execute("SELECT * FROM department_directory").fetchall()]
        baseline = {"files": {"grievance_category_master.csv": master, "department_directory.csv": directory,
                              "local_rules.csv": [], "fields.csv": []}}
    diffs = {}
    row_keys = {
        "department_directory.csv": ("department_id",),
        "grievance_category_master.csv": ("category_id",),
        "local_rules.csv": ("category_id", "taluka"),
        "fields.csv": ("field_id",),
    }
    for name, rows in candidate["document"]["files"].items():
        keys = row_keys[name]
        before = {tuple(row[key] for key in keys): row for row in baseline["files"][name]}
        after = {tuple(row[key] for key in keys): row for row in rows}
        added = [dict(zip(keys, key)) for key in sorted(after.keys() - before.keys())]
        removed = [dict(zip(keys, key)) for key in sorted(before.keys() - after.keys())]
        changed = []
        for key in sorted(before.keys() & after.keys()):
            # Ignore live-table technical columns such as updated_at.
            changes = {field: {"before": before[key].get(field), "after": value}
                       for field, value in after[key].items() if before[key].get(field) != value}
            if changes:
                changed.append({**dict(zip(keys, key)), "changes": changes})
        diffs[name] = {"added": added, "removed": removed, "changed": changed}
    return {"version": version, "checksum": candidate["checksum"], "active_version": active["version"],
            "generation": active["generation"], "counts": candidate["counts"], "files": diffs}
