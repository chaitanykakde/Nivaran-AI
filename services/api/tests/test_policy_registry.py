"""Real PostgreSQL registry transactions and authorized API workflows.

Set NIVARAN_POLICY_TEST_DSN to a loopback database named nivaran_policy_test.
Each test owns a random schema and never reads/modifies an application database.
"""
import csv
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from guards.officer_auth import OfficerPrincipal, issue_token
from main import app
from nivaran_catalog.policy_snapshots import CONFIG_FILES, MASTER, validate_snapshot
from nivaran_db import policy_store as store
from routers import policies

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "packages/catalog/tests/fixtures/policy_updates"
MIGRATION = ROOT / "packages/seed-data/sql/98f-policy-snapshots.sql"


def config(version="V2"):
    return {name: (FIXTURES / version / name).read_bytes() for name in CONFIG_FILES}


@pytest.fixture
def registry(monkeypatch):
    dsn = os.getenv("NIVARAN_POLICY_TEST_DSN")
    if not dsn:
        pytest.skip("Set NIVARAN_POLICY_TEST_DSN for the isolated PostgreSQL policy suite")
    info = conninfo_to_dict(dsn)
    assert info.get("host") in {"127.0.0.1", "localhost", "::1"}
    assert info.get("dbname") == "nivaran_policy_test"
    schema = "policy_test_" + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))

    def connect(*, readonly=False):
        db = psycopg.connect(dsn, row_factory=dict_row, options=f"-c search_path={schema},public")
        db.read_only = readonly
        return db

    try:
        with connect() as db:
            for name in ("10-department_directory.sql", "20-category_master.sql"):
                db.execute((ROOT / "packages/seed-data/sql" / name).read_text())
            for name, table in (("department_directory.csv", "department_directory"), (MASTER, "category_master")):
                with (ROOT / "packages/seed-data/csv" / name).open(encoding="utf-8-sig") as stream:
                    reader = csv.DictReader(stream)
                    rows = list(reader)
                query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table), sql.SQL(",").join(map(sql.Identifier, reader.fieldnames)),
                    sql.SQL(",").join(sql.Placeholder() for _ in reader.fieldnames))
                db.cursor().executemany(query, [tuple(row[key] for key in reader.fieldnames) for row in rows])
            # Sentinels for unchanged historical/live/work data, not a live-case simulator.
            db.execute("CREATE TABLE grievance_history(grievance_id text PRIMARY KEY,payload jsonb)")
            with (ROOT / "packages/seed-data/csv/mock_grievance_history.csv").open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            db.cursor().executemany("INSERT INTO grievance_history VALUES (%s,%s)", [(row["grievance_id"], Jsonb(row)) for row in rows])
            db.execute("CREATE TABLE grievances(grievance_id text PRIMARY KEY,payload jsonb)")
            db.execute("INSERT INTO grievances VALUES ('existing-case','{\"original_date\":\"2026-12-25\"}')")
            db.execute("CREATE TABLE incident_work_orders(id text PRIMARY KEY)")
            db.execute("INSERT INTO incident_work_orders VALUES ('existing-order')")
            db.execute(MIGRATION.read_text())
        monkeypatch.setattr(policies, "_connect", connect)
        monkeypatch.setenv("NIVARAN_POLICY_UPDATES", "1")
        monkeypatch.setenv("OFFICER_JWT_SECRET", "synthetic-policy-test-only-secret")
        monkeypatch.delenv("OFFICER_API_TOKEN", raising=False)
        yield connect
    finally:
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def stage(connect, version="V2", files=None):
    with connect() as db:
        return store.stage_snapshot(db, validate_snapshot(version, config(version) if files is None else files), "fixture-operator")


def activate(connect, version="V2", previous=None, checksum=None):
    with connect() as db:
        digest = checksum or store.get_snapshot(db, version)["checksum"]
        return store.activate_snapshot(db, version, digest, previous, "fixture-operator")


def assert_existing_data(db):
    assert db.execute("SELECT count(*) AS n FROM grievance_history").fetchone()["n"] == 800
    assert db.execute("SELECT payload FROM grievances").fetchone()["payload"] == {"original_date": "2026-12-25"}
    assert db.execute("SELECT count(*) AS n FROM incident_work_orders").fetchone()["n"] == 1
    assert db.execute("SELECT count(*) AS n FROM category_master").fetchone()["n"] == 30
    assert db.execute("SELECT count(*) AS n FROM department_directory").fetchone()["n"] == 20


@pytest.mark.parametrize("version", ["V2", "V3", "V4"])
def test_persistent_complete_snapshots_without_activation(registry, version):
    result = stage(registry, version)
    assert result["outcome"] == "VALIDATED"
    with registry() as db:
        saved = store.get_snapshot(db, version)
        assert saved["checksum"] == result["checksum"]
        assert set(saved["document"]["files"]) == set(CONFIG_FILES)
        assert store.current_policy(db)["legacy_catalog"] is True
        assert len(store.history(db)["imports"]) == 1
        assert_existing_data(db)


@pytest.mark.parametrize("filename,line,code", [
    ("duplicate_id.csv", 52, "duplicate_key"), ("unknown_department.csv", 9, "unknown_department"),
    ("unknown_field.csv", 8, "unknown_field"), ("unsafe_closure.csv", 18, "unsafe_closure"),
])
def test_bad_v3_is_durable_rejection_with_v2_unchanged(registry, filename, line, code):
    stage(registry)
    first = activate(registry)
    files = config("V3")
    files[MASTER] = (FIXTURES / "invalid_V3" / filename).read_bytes()
    result = stage(registry, "V3", files)
    assert result["outcome"] == "REJECTED"
    assert any(e["row"] == line and e["code"] == code for e in result["errors"])
    with registry() as db:
        current = store.current_policy(db)
        assert current["version"] == "V2" and current["checksum"] == first["checksum"]
        assert db.execute("SELECT count(*) AS n FROM policy_versions").fetchone()["n"] == 1
        assert db.execute("SELECT count(*) AS n FROM policy_application_jobs").fetchone()["n"] == 1
        assert any(run["outcome"] == "REJECTED" for run in store.history(db)["imports"])
        assert_existing_data(db)


def test_sequential_activation_reimport_and_preview(registry):
    for version in ("V2", "V3", "V4"):
        assert stage(registry, version)["outcome"] == "VALIDATED"
        assert stage(registry, version)["outcome"] == "VALIDATED"
    with registry() as db:
        preview = store.preview_snapshot(db, "V2")
        assert preview["active_version"] is None
        master_diff = preview["files"][MASTER]
        assert len(master_diff["added"]) == 10
        c001 = next(row for row in master_diff["changed"] if row["category_id"] == "C001")
        assert c001["changes"]["responsible_department_id"] == {"before": "D001", "after": "D021"}
        assert store.current_policy(db)["version"] is None  # preview is read-only
    first = activate(registry)
    repeated = activate(registry)
    assert repeated["already_active"] and not repeated["activated"]
    assert first["activation_id"] == repeated["activation_id"]
    with registry() as db:
        c001 = next(row for row in store.preview_snapshot(db, "V3")["files"][MASTER]["changed"] if row["category_id"] == "C001")
        assert c001["changes"]["sla_days"] == {"before": 4, "after": 2}
    activate(registry, "V3", "V2")
    final = activate(registry, "V4", "V3")
    assert final["generation"] == 3 and final["application_status"] == "PENDING"
    with registry() as db:
        assert db.execute("SELECT count(*) AS n FROM policy_versions").fetchone()["n"] == 3
        assert db.execute("SELECT count(*) AS n FROM policy_activations").fetchone()["n"] == 3
        assert db.execute("SELECT count(*) AS n FROM policy_application_jobs").fetchone()["n"] == 3
        assert_existing_data(db)


def test_same_version_changed_content_cannot_replace_snapshot(registry):
    first = stage(registry)
    files = config()
    files[MASTER] = files[MASTER].replace(b"Eligible subject to original safeguards", b"Reviewed subject to original safeguards", 1)
    assert validate_snapshot("V2", files).valid
    result = stage(registry, files=files)
    assert result["outcome"] == "CONFLICT"
    with registry() as db:
        assert store.get_snapshot(db, "V2")["checksum"] == first["checksum"]
        assert store.current_policy(db)["version"] is None
        assert store.history(db)["imports"][0]["outcome"] == "CONFLICT"


def test_concurrent_different_content_imports_do_not_overwrite_a_version(registry):
    original = config()
    changed = dict(original)
    changed[MASTER] = changed[MASTER].replace(b"Eligible subject to original safeguards", b"Reviewed subject to original safeguards", 1)
    barrier = Barrier(2)

    def worker(files):
        barrier.wait(timeout=10)
        return stage(registry, files=files)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, [original, changed]))
    assert sorted(result["outcome"] for result in results) == ["CONFLICT", "VALIDATED"]
    winner = next(result for result in results if result["outcome"] == "VALIDATED")
    with registry() as db:
        assert store.get_snapshot(db, "V2")["checksum"] == winner["checksum"]
        assert len(store.history(db)["versions"]) == 1
        assert len(store.history(db)["imports"]) == 2
        assert store.current_policy(db)["legacy_catalog"]


def test_checksum_stale_and_out_of_order_activation_fail_without_side_effects(registry):
    for version in ("V2", "V3", "V4"):
        stage(registry, version)
    with pytest.raises(store.PolicyConflict):
        activate(registry, "V3", None)
    with pytest.raises(store.PolicyConflict):
        activate(registry, "V2", None, "0" * 64)
    activate(registry)
    with pytest.raises(store.PolicyConflict):
        activate(registry, "V3", None)
    with pytest.raises(store.PolicyConflict):
        activate(registry, "V4", "V2")
    with registry() as db:
        assert store.current_policy(db)["version"] == "V2"
        assert db.execute("SELECT count(*) AS n FROM policy_activations").fetchone()["n"] == 1


def test_concurrent_same_activation_creates_one_event_and_job(registry):
    stage(registry)
    stage(registry, "V3")
    activate(registry)
    barrier = Barrier(2)

    def worker():
        barrier.wait(timeout=10)
        return activate(registry, "V3", "V2")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))
    assert sum(result["activated"] for result in results) == 1
    assert results[0]["activation_id"] == results[1]["activation_id"]
    with registry() as db:
        assert db.execute("SELECT count(*) AS n FROM policy_application_jobs").fetchone()["n"] == 2
        assert store.current_policy(db)["generation"] == 2


def test_readers_see_old_complete_snapshot_until_commit(registry):
    stage(registry)
    stage(registry, "V3")
    activate(registry)
    with registry() as writer:
        digest = store.get_snapshot(writer, "V3")["checksum"]
        store.activate_snapshot(writer, "V3", digest, "V2", "fixture-operator")
        with registry(readonly=True) as reader:
            old = store.current_policy(reader)
            assert old["version"] == "V2"
            assert len(old["document"]["files"][MASTER]) == 40
    with registry(readonly=True) as reader:
        new = store.current_policy(reader)
        assert new["version"] == "V3" and len(new["document"]["files"][MASTER]) == 50


@pytest.mark.parametrize("failure_table", ["policy_application_jobs", "policy_active"])
def test_database_failure_rolls_back_pointer_event_and_application_job(registry, failure_table):
    stage(registry)
    stage(registry, "V3")
    activate(registry)
    with registry() as db:
        db.execute("""CREATE FUNCTION fail_policy_test() RETURNS trigger LANGUAGE plpgsql AS $$
                      BEGIN RAISE EXCEPTION 'injected storage failure'; END; $$""")
        action = "INSERT" if failure_table == "policy_application_jobs" else "UPDATE"
        db.execute(sql.SQL("CREATE TRIGGER injected_failure BEFORE {} ON {} FOR EACH ROW EXECUTE FUNCTION fail_policy_test()")
                   .format(sql.SQL(action), sql.Identifier(failure_table)))
    with pytest.raises(psycopg.errors.RaiseException):
        activate(registry, "V3", "V2")
    with registry() as db:
        assert store.current_policy(db)["version"] == "V2"
        assert db.execute("SELECT count(*) AS n FROM policy_activations").fetchone()["n"] == 1
        assert db.execute("SELECT count(*) AS n FROM policy_application_jobs").fetchone()["n"] == 1


def test_immutable_records_and_replayed_migration_keep_state(registry):
    stage(registry)
    original = activate(registry)
    for table in ("policy_versions", "policy_import_runs", "policy_activations"):
        for action in (sql.SQL("DELETE FROM {}"), sql.SQL("UPDATE {} SET created_at=now()")):
            with pytest.raises(psycopg.errors.ObjectNotInPrerequisiteState):
                with registry() as db:
                    db.execute(action.format(sql.Identifier(table)))
    with registry() as db:
        db.execute(MIGRATION.read_text())
    with registry() as db:
        assert store.current_policy(db)["activation_id"] == original["activation_id"]
        assert db.execute("SELECT count(*) AS n FROM policy_application_jobs").fetchone()["n"] == 1


def headers(role="SUPER_ADMIN"):
    principal = OfficerPrincipal("fixture-admin", "fixture-admin", role, "D001" if role == "OFFICER" else None, None, False)
    return {"Authorization": "Bearer " + issue_token(principal)}


def uploads(files):
    return [("files", (name, body, "text/csv")) for name, body in files.items()]


def test_authorized_api_import_preview_activation_and_history(registry):
    with TestClient(app) as client:
        response = client.post("/api/officer/policies/import", headers=headers(), data={"version": "V2"}, files=uploads(config()))
        assert response.status_code == 200, response.text
        candidate = response.json()
        assert client.get("/api/officer/policies/V2/preview", headers=headers("RESOLVING_OFFICER")).status_code == 200
        request = {"checksum": candidate["checksum"], "expected_active_version": None}
        wrong = client.post("/api/officer/policies/V2/activate", headers=headers(), json={**request, "checksum": "0" * 64})
        assert wrong.status_code == 409
        assert client.get("/api/officer/policies/active", headers=headers()).json()["legacy_catalog"]
        activated = client.post("/api/officer/policies/V2/activate", headers=headers(), json=request)
        assert activated.status_code == 200, activated.text
        repeated = client.post("/api/officer/policies/V2/activate", headers=headers(), json=request)
        assert repeated.json()["activation_id"] == activated.json()["activation_id"]
        assert client.get("/api/officer/policies/active", headers=headers("SUPER_ADMIN_READONLY")).json()["version"] == "V2"
        assert client.get("/api/officer/policies/history", headers=headers()).json()["versions"][0]["application_status"] == "PENDING"
        assert client.get("/api/officer/policies/V4", headers=headers()).status_code == 404
        # Test data cannot be submitted as configuration, and rejection is audited.
        bad = config("V3")
        bad["policy_cases.csv"] = b"private test text"
        rejected = client.post("/api/officer/policies/import", headers=headers(), data={"version": "V3"}, files=uploads(bad))
        assert rejected.status_code == 422 and "private test text" not in rejected.text
        history = client.get("/api/officer/policies/history", headers=headers()).json()
        assert history["imports"][0]["outcome"] == "REJECTED"


def test_duplicate_uploads_are_rejected_and_audited(registry):
    files = uploads(config())
    files[-1] = files[0]
    with TestClient(app) as client:
        response = client.post("/api/officer/policies/import", headers=headers(), data={"version": "V2"}, files=files)
        assert response.status_code == 422
    with registry() as db:
        assert store.history(db)["imports"][0]["issues"][0]["code"] == "file_set"
        assert store.history(db)["versions"] == []


@pytest.mark.parametrize("role,status", [("OFFICER", 403), ("SUPER_ADMIN_READONLY", 405)])
def test_write_permissions_fail_before_database_access(monkeypatch, role, status):
    monkeypatch.setenv("OFFICER_JWT_SECRET", "synthetic-policy-test-only-secret")
    monkeypatch.setenv("NIVARAN_POLICY_UPDATES", "1")
    monkeypatch.setattr(policies, "_connect", lambda **kwargs: pytest.fail("Unauthorized database access"))
    with TestClient(app) as client:
        response = client.post("/api/officer/policies/V2/activate", headers=headers(role),
                               json={"checksum": "0" * 64, "expected_active_version": None})
        assert response.status_code == status


def test_disabled_unauthenticated_and_incomplete_activation_reject(monkeypatch):
    monkeypatch.setenv("OFFICER_JWT_SECRET", "synthetic-policy-test-only-secret")
    monkeypatch.setenv("NIVARAN_POLICY_UPDATES", "0")
    monkeypatch.setattr(policies, "_connect", lambda **kwargs: pytest.fail("Unexpected database access"))
    with TestClient(app) as client:
        assert client.get("/api/officer/policies/active", headers=headers()).status_code == 404
        assert client.get("/api/officer/policies/active").status_code == 401
        monkeypatch.setenv("NIVARAN_POLICY_UPDATES", "1")
        response = client.post("/api/officer/policies/V2/activate", headers=headers(), json={"checksum": "0" * 64})
        assert response.status_code == 422  # an explicit compare-and-swap expectation is required


def test_evaluator_reads_atomic_registry_snapshot_and_stays_pinned(registry):
    from datetime import date
    from nivaran_catalog.policy_evaluator import PolicyEvaluator

    stage(registry)
    activate(registry)
    with registry(readonly=True) as db:
        v2 = PolicyEvaluator.from_record(store.current_policy(db))
    stage(registry, "V3")
    activate(registry, "V3", "V2")
    with registry(readonly=True) as db:
        v3 = PolicyEvaluator.from_record(store.current_policy(db))
        assert store.current_policy(db)["application_status"] == "PENDING"
        assert_existing_data(db)
    query = {"category_id": "C001", "taluka": "Nanded", "submitted_on": date(2026, 12, 25)}
    assert v2.evaluate(**query).due_date == date(2026, 12, 29)
    assert v3.evaluate(**query).due_date == date(2026, 12, 27)
    assert v2.version == "V2" and v3.version == "V3"
