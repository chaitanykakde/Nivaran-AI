"""Real offline HTTP policy/workflow acceptance; never changes deployed policies."""

import argparse
import os
from pathlib import Path

from workflow_checks.environment import LocalWorkflowLab
from workflow_checks.scenarios import (
    addressal_escalation,
    agent_workflow,
    informational_resolution,
    policy_transitions,
    visual_confirmation_workflow,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=None)
    parser.add_argument(
        "--remote-disposable-schema",
        action="store_true",
        help="Explicitly verify a disposable schema on the configured cloud database; never live case tables",
    )
    parser.add_argument(
        "--skip-browser",
        action="store_true",
        help="Run backend workflows only; browser verification is reported separately",
    )
    parser.add_argument(
        "--output", type=Path, default=Path(".local/policy-workflow-checks")
    )
    args = parser.parse_args()
    dsn = args.database_url or os.environ.get("DATABASE_URL")
    if not dsn:
        parser.error("Supply the isolated database URL")
    with LocalWorkflowLab(
        dsn,
        args.output,
        remote_schema=args.remote_disposable_schema,
        browser=not args.skip_browser,
    ) as lab:
        policy_transitions(lab)
        from workflow_checks.source_scenarios import source_workflows
        source_workflows(lab)
        agent_workflow(lab)
        informational_resolution(lab)
        addressal_escalation(lab)
        visual_confirmation_workflow(lab)
        lab.report()
    print("All isolated policy/workflow checks passed; fixture schema removed.")


if __name__ == "__main__":
    main()
