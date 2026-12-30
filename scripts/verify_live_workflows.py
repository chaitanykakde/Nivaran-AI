"""Opt-in real LLM workflows using synthetic complaints in a disposable schema.

Never runs as part of offline CI or the ordinary deployment gate. External
citizen messages, geocoding and tracing stay disabled; embeddings remain mock.
"""

import argparse
import os
from pathlib import Path

from workflow_checks.cloud_scenarios import notice_workflows
from workflow_checks.environment import LocalWorkflowLab
from workflow_checks.live_scenarios import run_live_workflows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--remote-disposable-schema", action="store_true")
    parser.add_argument(
        "--notice-only",
        action="store_true",
        help="Run only the uploaded-notice live scenarios under V4",
    )
    parser.add_argument("--output", type=Path, default=Path(".local/live-workflows"))
    args = parser.parse_args()
    dsn = args.database_url or os.getenv("DATABASE_URL")
    if not dsn:
        parser.error("Database configuration required")
    with LocalWorkflowLab(
        dsn,
        args.output,
        remote_schema=args.remote_disposable_schema,
        browser=False,
        live_models=True,
    ) as lab:
        if args.notice_only:
            from workflow_checks.scenarios import upload

            previous = None
            for version in ["V2", "V3", "V4"]:
                checked = upload(lab, version)
                lab.call(
                    "POST",
                    f"/api/officer/policies/{version}/activate",
                    headers=lab.admin,
                    json={
                        "checksum": checked["checksum"],
                        "expected_active_version": previous,
                    },
                )
                previous = version
            from workflow_checks.live_scenarios import observe_models

            observe_models(lab)
        else:
            run_live_workflows(lab)
        notice_workflows(lab)
        from workflow_checks.source_scenarios import source_workflows
        source_workflows(lab, live=True)
        lab.report()
    print(
        "Live workflows passed; isolated schema removed. No live citizen cases created."
    )


if __name__ == "__main__":
    main()
