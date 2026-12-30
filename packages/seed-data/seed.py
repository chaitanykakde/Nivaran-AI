"""Idempotent Postgres seeder for synthetic Nivaran AI fixtures.

Defaults to packages/seed-data/fixtures/. Override with --csv-dir or SEED_DATA_DIR.
Safe to re-run: every write is an UPSERT keyed by the catalog primary keys.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import loader

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _extra in (_REPO_ROOT / "packages" / "catalog", _REPO_ROOT / "packages" / "db"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from nivaran_catalog.pii_scrubber import scrub_text  # noqa: E402
from nivaran_catalog.talukas import taluka_id_for_name  # noqa: E402
from nivaran_db.passwords import hash_password  # noqa: E402

try:
    import psycopg
except ImportError as exc:  # pragma: no cover - environment guard
    raise SystemExit(
        "psycopg is required to seed Postgres. Install with: pip install 'psycopg[binary]'"
    ) from exc


def _normalize_dsn(raw: str) -> str:
    return (
        raw.replace("postgresql+psycopg://", "postgresql://")
        .replace("postgresql+psycopg2://", "postgresql://")
    )


def default_dsn() -> str:
    env = os.environ.get("DATABASE_URL") or os.environ.get("SEED_DATABASE_URL")
    if env:
        return _normalize_dsn(env)
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5433")
    db = os.environ.get("POSTGRES_DB", "nivaran")
    user = os.environ.get("POSTGRES_USER", "nivaran")
    password = os.environ.get("POSTGRES_PASSWORD", "nivaran_dev_only")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


def materialize_source(source: str | None, csv_dir: str | None) -> Path:
    """Resolve a local CSV directory or download fixtures from s3://..."""
    raw = (source or csv_dir or os.environ.get("SEED_DATA_SOURCE") or "").strip()
    if raw.startswith("s3://"):
        parsed = urlparse(raw)
        bucket = parsed.netloc
        prefix = parsed.path.lstrip("/")
        if prefix and not prefix.endswith("/"):
            prefix += "/"
        dest = Path(tempfile.mkdtemp(prefix="nivaran-seed-"))
        cmd = [
            "aws", "s3", "cp", f"s3://{bucket}/{prefix}", str(dest),
            "--recursive",
            "--exclude", "*",
            "--include", "*.csv",
        ]
        subprocess.run(cmd, check=True)
        return dest
    if raw:
        return Path(raw)
    return loader.default_csv_dir()


def apply_sql_dir(conn: psycopg.Connection, sql_dir: Path) -> None:
    for path in sorted(sql_dir.glob("*.sql")):
        # 99-ttl_cleanup.sql is a maintenance DELETE, not init DDL.
        if path.name.startswith("99-"):
            continue
        conn.execute(path.read_text(encoding="utf-8"))


def seed_database(csv_dir: Path, dsn: str, apply_ddl: bool = False) -> dict[str, int]:
    report = loader.validate_all(csv_dir)
    if not report.ok:
        raise SystemExit(report.render())

    departments = loader.load_departments(csv_dir / "department_directory.csv")
    categories = loader.load_categories(csv_dir / "grievance_category_master.csv")
    history = loader.load_history(csv_dir / "mock_grievance_history.csv")
    talukas = sorted({row.broad_location_taluka for row in history if row.broad_location_taluka})

    with psycopg.connect(dsn) as conn:
        if apply_ddl:
            apply_sql_dir(conn, Path(__file__).resolve().parent / "sql")

        with conn.cursor() as cur:
            for dept in departments.values():
                cur.execute(
                    """
                    INSERT INTO department_directory (
                        department_id, department_name, service_scope, jurisdiction_type,
                        jurisdiction_mapping, contact_email_demo, contact_channel,
                        mock_webhook_id, is_real_contact, notes, updated_at
                    ) VALUES (
                        %(department_id)s, %(department_name)s, %(service_scope)s,
                        %(jurisdiction_type)s, %(jurisdiction_mapping)s, %(contact_email_demo)s,
                        %(contact_channel)s, %(mock_webhook_id)s, %(is_real_contact)s,
                        %(notes)s, NOW()
                    )
                    ON CONFLICT (department_id) DO UPDATE SET
                        department_name = EXCLUDED.department_name,
                        service_scope = EXCLUDED.service_scope,
                        jurisdiction_type = EXCLUDED.jurisdiction_type,
                        jurisdiction_mapping = EXCLUDED.jurisdiction_mapping,
                        contact_email_demo = EXCLUDED.contact_email_demo,
                        contact_channel = EXCLUDED.contact_channel,
                        mock_webhook_id = EXCLUDED.mock_webhook_id,
                        is_real_contact = EXCLUDED.is_real_contact,
                        notes = EXCLUDED.notes,
                        updated_at = NOW()
                    """,
                    dept.__dict__,
                )

            for taluka_name in talukas:
                cur.execute(
                    """
                    INSERT INTO talukas (taluka_name, taluka_id, is_active, updated_at)
                    VALUES (%s, %s, TRUE, NOW())
                    ON CONFLICT (taluka_name) DO UPDATE SET
                        taluka_id = COALESCE(talukas.taluka_id, EXCLUDED.taluka_id),
                        updated_at = NOW()
                    """,
                    (taluka_name, taluka_id_for_name(taluka_name)),
                )

            for cat in categories.values():
                dept_id = loader.resolve_department(cat.responsible_department_id, departments)
                cur.execute(
                    """
                    INSERT INTO category_master (
                        category_id, category, subcategory, responsible_department_id,
                        responsible_department, default_assignee, sla_days, sensitive,
                        identity_hiding, default_priority, auto_resolution_allowed,
                        policy_note, updated_at
                    ) VALUES (
                        %(category_id)s, %(category)s, %(subcategory)s,
                        %(responsible_department_id)s, %(responsible_department)s,
                        %(default_assignee)s, %(sla_days)s, %(sensitive)s,
                        %(identity_hiding)s, %(default_priority)s,
                        %(auto_resolution_allowed)s, %(policy_note)s, NOW()
                    )
                    ON CONFLICT (category_id) DO UPDATE SET
                        category = EXCLUDED.category,
                        subcategory = EXCLUDED.subcategory,
                        responsible_department_id = EXCLUDED.responsible_department_id,
                        responsible_department = EXCLUDED.responsible_department,
                        default_assignee = EXCLUDED.default_assignee,
                        sla_days = EXCLUDED.sla_days,
                        sensitive = EXCLUDED.sensitive,
                        identity_hiding = EXCLUDED.identity_hiding,
                        default_priority = EXCLUDED.default_priority,
                        auto_resolution_allowed = EXCLUDED.auto_resolution_allowed,
                        policy_note = EXCLUDED.policy_note,
                        updated_at = NOW()
                    """,
                    {**cat.__dict__, "responsible_department_id": dept_id},
                )

            for row in history if os.getenv("SEED_INCLUDE_HISTORY", "1") == "1" else []:
                dept_id = loader.resolve_department(row.department_id, departments)
                cur.execute(
                    """
                    INSERT INTO grievance_history (
                        grievance_id, complaint_text, category_id, category, subcategory,
                        department_id, broad_location_taluka, broad_location_locality,
                        submission_date, resolution_date, status, resolution_text,
                        citizen_feedback, priority, sla_days, sensitive, identity_hiding,
                        resolution_actor, ai_auto_closed, data_origin, embedding, updated_at
                    ) VALUES (
                        %(grievance_id)s, %(complaint_text)s, %(category_id)s, %(category)s,
                        %(subcategory)s, %(department_id)s, %(broad_location_taluka)s,
                        %(broad_location_locality)s, %(submission_date)s, %(resolution_date)s,
                        %(status)s, %(resolution_text)s, %(citizen_feedback)s, %(priority)s,
                        %(sla_days)s, %(sensitive)s, %(identity_hiding)s, %(resolution_actor)s,
                        %(ai_auto_closed)s, %(data_origin)s, NULL, NOW()
                    )
                    ON CONFLICT (grievance_id) DO UPDATE SET
                        complaint_text = EXCLUDED.complaint_text,
                        category_id = EXCLUDED.category_id,
                        category = EXCLUDED.category,
                        subcategory = EXCLUDED.subcategory,
                        department_id = EXCLUDED.department_id,
                        broad_location_taluka = EXCLUDED.broad_location_taluka,
                        broad_location_locality = EXCLUDED.broad_location_locality,
                        submission_date = EXCLUDED.submission_date,
                        resolution_date = EXCLUDED.resolution_date,
                        status = EXCLUDED.status,
                        resolution_text = EXCLUDED.resolution_text,
                        citizen_feedback = EXCLUDED.citizen_feedback,
                        priority = EXCLUDED.priority,
                        sla_days = EXCLUDED.sla_days,
                        sensitive = EXCLUDED.sensitive,
                        identity_hiding = EXCLUDED.identity_hiding,
                        resolution_actor = EXCLUDED.resolution_actor,
                        ai_auto_closed = EXCLUDED.ai_auto_closed,
                        data_origin = EXCLUDED.data_origin,
                        updated_at = NOW()
                    """,
                    {**row.__dict__, "department_id": dept_id},
                )

            playbook_sql = Path(__file__).resolve().parent / "sql" / "86-resolution_playbook.sql"
            cur.execute(playbook_sql.read_text(encoding="utf-8"))
            if os.getenv("SEED_INCLUDE_HISTORY", "1") == "1":
                _upsert_historical_grievances(cur, history, departments)
            _seed_officer_accounts(cur)

            counts = {
                "departments": cur.execute("SELECT COUNT(*) FROM department_directory").fetchone()[0],
                "categories": cur.execute("SELECT COUNT(*) FROM category_master").fetchone()[0],
                "talukas": cur.execute("SELECT COUNT(*) FROM talukas").fetchone()[0],
                "history": cur.execute("SELECT COUNT(*) FROM grievance_history").fetchone()[0],
                "historical_grievances": cur.execute(
                    "SELECT COUNT(*) FROM grievances WHERE is_historical = TRUE"
                ).fetchone()[0],
                "rag_resolved_closed": cur.execute(
                    """
                    SELECT COUNT(*) FROM grievances
                    WHERE is_historical = TRUE AND status IN ('RESOLVED', 'CLOSED')
                    """
                ).fetchone()[0],
                "rag_public": cur.execute(
                    """
                    SELECT COUNT(*) FROM grievances
                    WHERE status IN ('RESOLVED', 'CLOSED')
                      AND sensitive = FALSE AND identity_hiding = FALSE
                    """
                ).fetchone()[0],
                "officers": cur.execute("SELECT COUNT(*) FROM officer_accounts").fetchone()[0],
            }

            orphans = cur.execute(
                """
                SELECT COUNT(*) FROM category_master c
                LEFT JOIN department_directory d
                  ON d.department_id = c.responsible_department_id
                WHERE d.department_id IS NULL
                """
            ).fetchone()[0]
            orphans += cur.execute(
                """
                SELECT COUNT(*) FROM grievance_history h
                LEFT JOIN category_master c ON c.category_id = h.category_id
                LEFT JOIN department_directory d ON d.department_id = h.department_id
                WHERE c.category_id IS NULL OR d.department_id IS NULL
                """
            ).fetchone()[0]
            if orphans:
                raise RuntimeError(f"orphaned foreign keys after seed: {orphans}")

        conn.commit()

    return counts


_HISTORY_STATUS = {
    "Resolved": "RESOLVED",
    "Closed": "RESOLVED",
    "In Progress": "IN_REVIEW",
    "Submitted": "SUBMITTED",
}


def _upsert_historical_grievances(cur, history, departments) -> None:
    """Copy the 800 fixture rows into unified grievances (is_historical=true)."""
    for row in history:
        dept_id = loader.resolve_department(row.department_id, departments)
        status = _HISTORY_STATUS.get(row.status, "SUBMITTED")
        complaint = scrub_text(row.complaint_text)
        cur.execute(
            """
            INSERT INTO grievances (
                grievance_id, category_id, responsible_department_id, broad_location_taluka,
                broad_location_locality, priority, privacy_mode, sensitive, identity_hiding,
                scrubbed_summary, complaint_text, resolution_text, status, submitted_at,
                resolved_at, sla_due_at, is_historical, legacy_source_id, taluka_id, occurred_at
            ) VALUES (
                %(grievance_id)s, %(category_id)s, %(department_id)s, %(taluka)s,
                %(locality)s, %(priority)s, %(privacy_mode)s, %(sensitive)s, %(identity_hiding)s,
                %(summary)s, %(complaint)s, %(resolution_text)s, %(status)s, %(submitted_at)s,
                %(resolved_at)s, %(sla_due_at)s, TRUE, %(legacy_source_id)s, %(taluka_id)s, %(submitted_at)s
            )
            ON CONFLICT (grievance_id) DO UPDATE SET
                category_id = EXCLUDED.category_id,
                responsible_department_id = EXCLUDED.responsible_department_id,
                broad_location_taluka = EXCLUDED.broad_location_taluka,
                complaint_text = EXCLUDED.complaint_text,
                resolution_text = EXCLUDED.resolution_text,
                status = EXCLUDED.status,
                sensitive = EXCLUDED.sensitive,
                identity_hiding = EXCLUDED.identity_hiding,
                is_historical = TRUE,
                legacy_source_id = EXCLUDED.legacy_source_id,
                taluka_id = EXCLUDED.taluka_id,
                updated_at = NOW()
            """,
            {
                "grievance_id": row.grievance_id,
                "category_id": row.category_id,
                "department_id": dept_id,
                "taluka": row.broad_location_taluka,
                "locality": row.broad_location_locality,
                "priority": row.priority,
                "privacy_mode": "MASKED_RELAY" if (row.sensitive or row.identity_hiding) else "ANONYMOUS",
                "sensitive": row.sensitive,
                "identity_hiding": row.identity_hiding,
                "summary": complaint[:500],
                "complaint": complaint,
                "resolution_text": scrub_text(row.resolution_text) if row.resolution_text else None,
                "status": status,
                "submitted_at": row.submission_date,
                "resolved_at": row.resolution_date,
                "sla_due_at": row.submission_date,
                "legacy_source_id": row.grievance_id,
                "taluka_id": taluka_id_for_name(row.broad_location_taluka),
            },
        )


def _seed_officer_accounts(cur) -> None:
    password = os.environ.get("OFFICER_SEED_PASSWORD", "nivaran_officer_dev_only")
    password_hash = hash_password(password)
    for i in range(1, 21):
        dept = f"D{i:03d}"
        cur.execute(
            """
            INSERT INTO officer_accounts (
                username, password_hash, role, department_id, taluka_scope, can_view_sensitive
            ) VALUES (%s, %s, 'OFFICER', %s, NULL, TRUE)
            ON CONFLICT (username) DO UPDATE SET
                department_id = EXCLUDED.department_id,
                role = 'OFFICER',
                is_active = TRUE
            """,
            (f"officer.{dept.lower()}", password_hash, dept),
        )
    cur.execute(
        """
        INSERT INTO officer_accounts (
            username, password_hash, role, department_id, taluka_scope, can_view_sensitive
        ) VALUES ('superadmin', %s, 'SUPER_ADMIN', NULL, NULL, FALSE)
        ON CONFLICT (username) DO UPDATE SET
            role = 'SUPER_ADMIN',
            department_id = NULL,
            taluka_scope = NULL,
            is_active = TRUE
        """,
        (password_hash,),
    )

    resolver_password = os.environ.get("RESOLVING_OFFICER_SEED_PASSWORD")
    if resolver_password:
        cur.execute(
            """INSERT INTO officer_accounts
               (username, password_hash, role, department_id, taluka_scope, can_view_sensitive)
               VALUES ('resolver', %s, 'RESOLVING_OFFICER', NULL, NULL, TRUE)
               ON CONFLICT (username) DO UPDATE SET can_view_sensitive = TRUE""",
            (hash_password(resolver_password),),
        )
    if os.environ.get("DEMO_ACCOUNTS_ENABLED", "0") == "1":
        _seed_demo_accounts(cur, password_hash)


def _seed_demo_accounts(cur, officer_password_hash: str) -> None:
    """Testing only: give every login type a known account and password."""
    for username, role, can_view_sensitive in (
        ("resolver", "RESOLVING_OFFICER", True),
        ("superadmin_readonly", "SUPER_ADMIN_READONLY", False),
    ):
        cur.execute(
            """INSERT INTO officer_accounts
               (username, password_hash, role, department_id, taluka_scope, can_view_sensitive)
               VALUES (%s, %s, %s, NULL, NULL, %s)
               ON CONFLICT (username) DO UPDATE SET
                   password_hash = EXCLUDED.password_hash,
                   role = EXCLUDED.role,
                   can_view_sensitive = EXCLUDED.can_view_sensitive,
                   is_active = TRUE""",
            (username, officer_password_hash, role, can_view_sensitive),
        )
    # Left unverified on purpose: the address is not real, so no email may be sent to it.
    cur.execute(
        """INSERT INTO citizens (email, password_hash) VALUES (%s, %s)
           ON CONFLICT (email) DO UPDATE SET password_hash = EXCLUDED.password_hash""",
        (
            os.environ.get("DEMO_CITIZEN_EMAIL", "citizen@example.test"),
            hash_password(os.environ.get("DEMO_CITIZEN_PASSWORD", "NivaranTest123")),
        ),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed Nivaran AI synthetic fixtures into Postgres")
    parser.add_argument("--csv-dir", default=None, help="CSV directory (default: fixtures/)")
    parser.add_argument(
        "--source",
        default=None,
        help="Local CSV directory or s3://bucket/prefix/ containing the three fixture CSVs",
    )
    parser.add_argument("--database-url", default=None, help="Postgres DSN")
    parser.add_argument("--apply-ddl", action="store_true", help="Apply packages/seed-data/sql/*.sql first")
    args = parser.parse_args(argv)

    csv_dir = materialize_source(args.source, args.csv_dir)
    dsn = _normalize_dsn(args.database_url) if args.database_url else default_dsn()
    counts = seed_database(csv_dir, dsn, apply_ddl=args.apply_ddl)
    print(
        "Seed complete: "
        f"{counts['departments']} departments, "
        f"{counts['categories']} categories, "
        f"{counts['talukas']} talukas, "
        f"{counts['history']} history rows, "
        f"{counts['historical_grievances']} unified historical grievances, "
        f"{counts['rag_resolved_closed']} resolved/closed, "
        f"{counts['rag_public']} public RAG rows, "
        f"{counts['officers']} officer accounts"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
