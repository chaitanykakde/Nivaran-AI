"""Run the local incident workflow checks against a disposable fixture database."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-llm", action="store_true", help="Also run the configured provider on synthetic cases")
    args = parser.parse_args()
    env = os.environ.copy()
    dsn = urlsplit(env.get("DATABASE_URL", ""))
    api = urlsplit(env.get("NIVARAN_SMOKE_URL", "http://127.0.0.1:8000"))
    if dsn.hostname not in {"127.0.0.1","localhost","::1"} or dsn.path != "/nivaran_desk" or api.hostname not in {"127.0.0.1","localhost","::1"}:
        parser.error("Use the loopback API and the nivaran_desk fixture database")
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT),str(ROOT/"services/api"),env.get("PYTHONPATH","")])
    env["LANGFUSE_ENABLED"] = "0"
    env["EMBEDDING_PROVIDER"] = "mock"
    env["EMBEDDING_REQUIRE_NEURAL"] = "0"
    env["STORAGE_BACKEND"] = "local"
    commands = [
        ("Policy, SLA, duplicate proof and dependency checks",
         ["-m","pytest","-o","addopts=","-q","services/api/tests/test_agent_workflow_units.py"],{}),
        ("Clustering, locality, privacy exclusions and precedent rules",
         ["-m","pytest","-o","addopts=","-q","services/enrichment-worker/tests/test_c123_cluster_rag.py"],{}),
        ("Public trace ordering and protected projection",
         ["-m","pytest","-o","addopts=","-q","services/api/tests/test_public_ai_logs.py"],
         {"NIVARAN_PUBLIC_TEST_URL":api.geturl()}),
        ("Joint dispatch through citizen confirmation",
         ["scripts/smoke_incident_agents.py"],{"NIVARAN_SMOKE_SCENARIO":"success"}),
        ("Two missing-proof revisions and human escalation",
         ["scripts/smoke_incident_agents.py"],{"NIVARAN_SMOKE_SCENARIO":"revision","NIVARAN_SMOKE_TALUKA":"Kandhar"}),
    ]
    if args.live_llm:
        commands.append(("Synthetic model benchmark",["scripts/benchmark_incident_agents.py"],{}))
    failures = 0
    for name, argv, overrides in commands:
        started = perf_counter()
        code = subprocess.run([sys.executable,*argv],cwd=ROOT,env={**env,**overrides},check=False).returncode
        print(f"{'PASS' if not code else 'FAIL'}  {name} ({perf_counter()-started:.2f}s)",flush=True)
        failures += bool(code)
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
