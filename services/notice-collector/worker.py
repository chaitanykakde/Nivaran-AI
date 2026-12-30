"""Independent collector. Owns every external notice read and model call."""

import argparse
from collections import Counter
from datetime import datetime
import json
import os
import time
from urllib.parse import urlsplit

from psycopg.conninfo import conninfo_to_dict
from psycopg import ProgrammingError
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from nivaran_contracts.notices import IST
from nivaran_db.conn import connect
from research import research
from fixtures import FIXTURE_ID, fixture_documents, seed_fixture_source
from gemini import GeminiError
from sources import seed_sources
from store import Document, collect_document, store_research

STAGING_DATABASE = "nivaran_notice_staging"


def require_local():
    dsn = urlsplit(os.environ.get("DATABASE_URL", ""))
    if dsn.scheme not in {
        "postgresql",
        "postgresql+psycopg",
        "postgres",
    } or dsn.hostname not in {"127.0.0.1", "::1"}:
        raise SystemExit(
            "Collector requires an explicit loopback PostgreSQL DATABASE_URL"
        )


def require_staging():
    dsn = urlsplit(os.environ.get("DATABASE_URL", ""))
    if (
        dsn.scheme not in {"postgresql", "postgresql+psycopg", "postgres"}
        or not dsn.hostname
        or dsn.path != f"/{STAGING_DATABASE}"
    ):
        raise SystemExit(
            f"Staging collector requires DATABASE_URL for {STAGING_DATABASE}"
        )
    with connect() as db:
        if db.execute("SELECT current_database()").fetchone()[0] != STAGING_DATABASE:
            raise SystemExit("Collector database does not match the staging target")


def require_deployment():
    """Require an explicit database identity; never infer a deployment target."""
    target = os.getenv("NIVARAN_NOTICE_TARGET_DATABASE", "").strip()
    if not target or target in {STAGING_DATABASE, "postgres", "template0", "template1"}:
        raise SystemExit("Set the explicit notice deployment database")
    if os.getenv("NIVARAN_OFFICIAL_NOTICES") != "1":
        raise SystemExit(
            "Enable official notices before starting the deployed collector"
        )
    try:
        config = conninfo_to_dict(
            os.environ.get("DATABASE_URL", "").replace(
                "postgresql+psycopg://", "postgresql://"
            )
        )
    except (ProgrammingError, ValueError):
        raise SystemExit("Invalid notice deployment database configuration") from None
    if not config.get("host") or config.get("dbname") != target:
        raise SystemExit(
            "Notice deployment database does not match the explicit target"
        )
    with connect() as db:
        identity = db.execute("SELECT current_database(), current_schema()").fetchone()
        if identity != (target, "public"):
            raise SystemExit(
                "Notice collector connected to the wrong database or schema"
            )


def require_target(*, fixture_mode=False, staging=False, deployment=False):
    if staging and deployment:
        raise SystemExit("Choose one notice collector target")
    if (staging or deployment) and fixture_mode:
        raise SystemExit("Remote notice collectors cannot process fixtures")
    if deployment:
        require_deployment()
    elif staging:
        require_staging()
    else:
        require_local()


def queue_daily(db, now):
    if now.hour >= 6:
        db.execute(
            """INSERT INTO notice_sync_runs(trigger,requested_by,scheduled_day)
                      VALUES ('DAILY','scheduler',%s) ON CONFLICT DO NOTHING""",
            (now.date(),),
        )


def execute_run(
    db,
    run,
    *,
    fixture_mode=False,
    discover=research,
    source_ids=None,
    allow_fixture_runs=True,
):
    total = Counter()
    results = []
    if run["trigger"] == "FIXTURE" and not allow_fixture_runs:
        summary = {"counts": {}, "sources": [], "error": "FIXTURES_DISABLED"}
        db.execute(
            """UPDATE notice_sync_runs SET status='SYNC_DEGRADED',finished_at=now(),summary=%s
                      WHERE run_id=%s""",
            (Jsonb(summary), run["run_id"]),
        )
        return {"run_id": str(run["run_id"]), "status": "SYNC_DEGRADED", **summary}
    db.execute(
        "UPDATE official_dept_notices SET status='EXPIRED',auto_resolve_eligible=false WHERE status='ACTIVE' AND valid_until<=now()"
    )
    requested = run.get("requested_source_id")
    if fixture_mode and requested:
        sources = []
        results.append(
            {
                "source_id": requested,
                "status": "SYNC_DEGRADED",
                "error": "OFFICIAL_SYNC_DISABLED",
            }
        )
    elif run["trigger"] == "UPLOAD":
        # Central uploads use one manual-review source, never every enabled source.
        sources = db.execute("""SELECT * FROM department_notice_sources
                                WHERE source_id='officer-upload' AND source_kind='UPLOAD' AND enabled""").fetchall()
        if not sources:
            results.append(
                {"status": "SYNC_DEGRADED", "error": "UPLOAD_SOURCE_UNAVAILABLE"}
            )
    elif fixture_mode or run["trigger"] == "FIXTURE":
        sources = db.execute(
            "SELECT * FROM department_notice_sources WHERE source_id=%s AND enabled",
            (FIXTURE_ID,),
        ).fetchall()
    else:
        if requested:
            source_ids = [requested]
        sources = db.execute(
            """SELECT * FROM department_notice_sources WHERE source_kind='OFFICIAL' AND enabled AND index_url IS NOT NULL
               AND (%s::text[] IS NULL OR source_id=ANY(%s)) ORDER BY source_id""",
            (source_ids, source_ids),
        ).fetchall()
        if requested and not sources:
            results.append(
                {
                    "source_id": requested,
                    "status": "SYNC_DEGRADED",
                    "error": "SOURCE_UNAVAILABLE",
                }
            )
    for source in sources:
        try:
            if run["trigger"] == "UPLOAD":
                data = bytes(run["upload_body"])
                mime = "application/pdf" if data.startswith(b"%PDF-") else "text/plain"
                from hashlib import sha256

                items = [
                    (
                        Document(
                            sha256(data).hexdigest(),
                            None,
                            data,
                            mime,
                            run["upload_title"],
                        ),
                        None,
                    )
                ]
            elif source["source_kind"] == "FIXTURE":
                items = fixture_documents(datetime.now(IST).date())
            else:
                catalog = {
                    "categories": db.execute(
                        """SELECT category_id, category, subcategory, responsible_department_id
                           FROM category_master WHERE responsible_department_id=ANY(%s)
                           ORDER BY category_id""",
                        (source["department_ids"],),
                    ).fetchall(),
                    "talukas": db.execute(
                        "SELECT taluka_id,taluka_name FROM talukas WHERE taluka_id IS NOT NULL"
                    ).fetchall(),
                    "source_taluka_ids": source["taluka_ids"],
                }
                notices, usage = discover(source, catalog)
                with db.transaction():
                    for notice in notices:
                        total[store_research(db, run["run_id"], source, notice)] += 1
                total["research_calls"] += 1
                total["input_tokens"] += usage.input_tokens
                total["output_tokens"] += usage.output_tokens
                results.append(
                    {
                        "source_id": source["source_id"],
                        "status": "COMPLETE",
                        "model": usage.model,
                        "notices": len(notices),
                    }
                )
                continue
            for item, fixture in items:
                with db.transaction():
                    status, _ = collect_document(
                        db,
                        run["run_id"],
                        source,
                        item,
                        fixture,
                        manual_only=run["trigger"] == "UPLOAD",
                    )
                total[status] += 1
            results.append({"source_id": source["source_id"], "status": "COMPLETE"})
        except Exception as error:
            failure = {
                "source_id": source["source_id"],
                "status": "SYNC_DEGRADED",
                "error": type(error).__name__,
            }
            if isinstance(error, GeminiError):
                failure["detail"] = str(error)
            results.append(failure)
    status = (
        "SYNC_DEGRADED"
        if any(item["status"] == "SYNC_DEGRADED" for item in results)
        else "COMPLETE"
    )
    summary = {"counts": dict(total), "sources": results}
    db.execute(
        """UPDATE notice_sync_runs SET status=%s,finished_at=now(),summary=%s
                  WHERE run_id=%s""",
        (status, Jsonb(summary), run["run_id"]),
    )
    return {"run_id": str(run["run_id"]), "status": status, **summary}


def run_once(*, fixture_mode=False, scheduled=False, staging=False, deployment=False):
    require_target(fixture_mode=fixture_mode, staging=staging, deployment=deployment)
    with connect() as db:
        db.row_factory = dict_row
        if not db.execute(
            "SELECT pg_try_advisory_xact_lock(481601) AS locked"
        ).fetchone()["locked"]:
            return None
        if scheduled:
            queue_daily(db, datetime.now(IST))
        run = db.execute("""SELECT * FROM notice_sync_runs WHERE status='QUEUED'
                          ORDER BY created_at,run_id LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
        if not run:
            return None
        db.execute(
            "UPDATE notice_sync_runs SET status='RUNNING',started_at=now() WHERE run_id=%s",
            (run["run_id"],),
        )
        return execute_run(
            db,
            run,
            fixture_mode=fixture_mode,
            allow_fixture_runs=not (staging or deployment),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fixtures", "once", "serve", "registry"])
    parser.add_argument(
        "--official",
        action="store_true",
        help="Enable registered official source reads and Gemini",
    )
    parser.add_argument(
        "--staging",
        action="store_true",
        help="Use only the dedicated notice staging database",
    )
    parser.add_argument(
        "--deployment",
        action="store_true",
        help="Use the explicitly configured application database, without fixtures",
    )
    args = parser.parse_args()
    if args.staging or args.deployment:
        if not args.official or args.command == "fixtures":
            parser.error("Remote collectors require --official and accept no fixtures")
    require_target(
        fixture_mode=not args.official, staging=args.staging, deployment=args.deployment
    )
    with connect() as db:
        seed_sources(db)
        if not args.official or args.command == "fixtures":
            seed_fixture_source(db)
    if args.command == "registry":
        return
    if args.command == "fixtures":
        with connect() as db:
            db.row_factory = dict_row
            db.execute("SELECT pg_advisory_xact_lock(481601)")
            run = db.execute("""INSERT INTO notice_sync_runs(trigger,requested_by,status,started_at)
                              VALUES ('FIXTURE','local-fixtures','RUNNING',now()) RETURNING *""").fetchone()
            print(json.dumps(execute_run(db, run, fixture_mode=True)), flush=True)
    elif args.command == "once":
        print(
            json.dumps(
                run_once(
                    fixture_mode=not args.official,
                    staging=args.staging,
                    deployment=args.deployment,
                )
            ),
            flush=True,
        )
    else:
        while True:
            try:
                result = run_once(
                    fixture_mode=not args.official,
                    scheduled=True,
                    staging=args.staging,
                    deployment=args.deployment,
                )
                if result:
                    print(json.dumps(result), flush=True)
            except Exception as error:  # noqa: BLE001 - service boundary, log no exception text
                # Database/provider exceptions may contain DSNs or document text.
                print(
                    json.dumps({"status": "RETRY", "error": type(error).__name__}),
                    flush=True,
                )
            time.sleep(3)


if __name__ == "__main__":
    main()
