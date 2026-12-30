"""Side-by-side API rollout on the existing host; run only after image gates.

Stage keeps the current API/workers running. An operator must verify and switch
the CloudFront origin before invoking workers. Never changes the active policy.
The private manifest retains the previous containers for rollback/draining.
"""

import argparse
import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def inspect(name):
    return json.loads(docker("inspect", name))[0]


def launch(old, name, image, sha, folder, *, port=None, environment=None, command=None):
    config = old["Config"]
    env = dict(item.split("=", 1) for item in config["Env"] if "=" in item)
    env["NIVARAN_RELEASE_SHA"] = sha
    env.update(environment or {})
    env_path = folder / (name + ".env")
    fd = os.open(env_path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as output:
        for key, value in env.items():
            if "\n" in value or "\r" in value:
                raise ValueError(
                    "Multiline environment requires an explicit reviewed deployment"
                )
            output.write(key + "=" + value + "\n")
    networks = list(old["NetworkSettings"]["Networks"])
    if len(networks) != 1:
        raise ValueError("Expected one reviewed application network")
    arguments = [
        "run",
        "-d",
        "--name",
        name,
        "--restart",
        "unless-stopped",
        "--network",
        networks[0],
        "--env-file",
        str(env_path),
        "--label",
        "org.opencontainers.image.revision=" + sha,
    ]
    for bind in old["HostConfig"].get("Binds") or []:
        arguments += ["-v", bind]
    if port is not None:
        arguments += ["-p", f"{port}:8000"]
    arguments += [image, *(command if command is not None else config["Cmd"])]
    docker(*arguments)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["stage", "workers"])
    parser.add_argument("--image", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--port", type=int, default=8003)
    parser.add_argument("--root", type=Path, default=Path("/opt/nivaran"))
    parser.add_argument("--enable-official-notices", action="store_true")
    parser.add_argument(
        "--notice-database",
        help="Explicit collector database; used only when staging notice activation",
    )
    args = parser.parse_args()
    if len(args.sha) != 40 or any(c not in "0123456789abcdef" for c in args.sha):
        raise ValueError("Exact commit required")
    if args.enable_official_notices != bool(args.notice_database):
        raise ValueError("Notice activation requires an explicit collector database")
    if args.phase != "stage" and args.enable_official_notices:
        raise ValueError("Worker flags come from the verified staged manifest")
    folder = args.root / "private" / ("rollout-" + args.sha)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    manifest = folder / "manifest.json"
    if args.phase == "stage":
        if manifest.exists():
            raise ValueError("Release already staged; inspect its private manifest")
        # Fail before any migration/container creation if a local adapter owns it.
        with socket.socket() as probe:
            probe.bind(("0.0.0.0", args.port))
        old = inspect("nivaran-api")
        candidate = "nivaran-api-" + args.sha[:12]
        # Only these reviewed additive changes. Do not replay legacy DDL, seed data
        # or apply snapshots while the old API is serving requests.
        migration = args.root / "releases" / args.sha / "packages/seed-data/sql"
        env_path = args.root / ".env"
        command = """import os,psycopg
from pathlib import Path
dsn=os.environ['DATABASE_URL'].replace('postgresql+psycopg://','postgresql://')
with psycopg.connect(dsn) as db:
 db.execute("SET LOCAL lock_timeout='3s'")
 for name in ('98l-sla-notification-delivery.sql','98m-intake-source-channels.sql',
              '98q-department-publication-sources.sql'):
  db.execute((Path('/migrations')/name).read_text())
 if db.execute("SELECT 1 FROM pg_roles WHERE rolname='nivaran_readonly'").fetchone():
  db.execute('GRANT SELECT ON sla_notifications TO nivaran_readonly')
print('Additive inbox/source migrations committed')
"""
        docker(
            "run",
            "--rm",
            "--env-file",
            str(env_path),
            "-v",
            str(migration) + ":/migrations:ro",
            args.image,
            "python",
            "-c",
            command,
        )
        environment = {}
        collector = None
        if args.enable_official_notices:
            environment = {"NIVARAN_OFFICIAL_NOTICES": "1"}
            collector = "nivaran-notice-collector-" + args.sha[:12]
            launch(
                old,
                collector,
                args.image,
                args.sha,
                folder,
                environment={
                    **environment,
                    "NIVARAN_NOTICE_TARGET_DATABASE": args.notice_database,
                },
                command=[
                    "python",
                    "services/notice-collector/worker.py",
                    "serve",
                    "--official",
                    "--deployment",
                ],
            )
            time.sleep(3)
            if not inspect(collector)["State"]["Running"]:
                raise RuntimeError("Collector failed; original API remains serving")
            docker(
                "exec",
                collector,
                "python",
                "services/notice-collector/worker.py",
                "registry",
                "--official",
                "--deployment",
            )
        launch(
            old,
            candidate,
            args.image,
            args.sha,
            folder,
            port=args.port,
            environment=environment,
        )
        ready = False
        for _ in range(45):
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{args.port}/api/health", timeout=3
                ) as response:
                    ready = json.load(response).get("build") == args.sha
            except (OSError, ValueError) as exc:
                print("Candidate not ready:", type(exc).__name__, flush=True)
            if ready:
                break
            if not inspect(candidate)["State"]["Running"]:
                break
            time.sleep(2)
        if not ready:
            docker("stop", candidate)
            raise RuntimeError("Candidate failed readiness; old API remains serving")
        manifest.write_text(
            json.dumps(
                {
                    "sha": args.sha,
                    "image": args.image,
                    "candidate": candidate,
                    "port": args.port,
                    "previous_api": old["Config"]["Image"],
                    "workers": {},
                    "environment": environment,
                    "notice_collector": collector,
                    "phase": "READY_FOR_ORIGIN_SWITCH",
                },
                indent=2,
            )
        )
        print(
            "Candidate API healthy; original API/workers remain running. Switch and verify origin before workers."
        )
        return
    state = json.loads(manifest.read_text())
    # The caller attests that origin deployment and public health were verified.
    if os.getenv("NIVARAN_ORIGIN_SWITCH_VERIFIED") != args.sha:
        raise ValueError("Verified public origin switch required before worker rollout")
    for name in (
        "nivaran-outbox",
        "nivaran-ec2-planner-1",
        "nivaran-ec2-judge-1",
        "nivaran-worker",
        "nivaran-routing",
        "nivaran-reembed",
        "nivaran-sla",
        "nivaran-resolution",
    ):
        old = inspect(name)
        backup = name + "-previous-" + args.sha[:12]
        candidate = name + "-next-" + args.sha[:12]
        launch(
            old,
            candidate,
            args.image,
            args.sha,
            folder,
            environment=state.get("environment"),
        )
        time.sleep(3)
        if not inspect(candidate)["State"]["Running"]:
            raise RuntimeError(
                "Worker candidate failed; old worker remains running: " + name
            )
        docker("rename", name, backup)
        docker("rename", candidate, name)
        docker("stop", "--time", "45", backup)
        state["workers"][name] = {"previous": backup, "image": old["Config"]["Image"]}
        manifest.write_text(json.dumps(state, indent=2))
        print("Worker replaced with overlapping availability:", name, flush=True)
    backup_api = "nivaran-api-previous-" + args.sha[:12]
    docker("rename", "nivaran-api", backup_api)
    docker("rename", state["candidate"], "nivaran-api")
    state.update(
        phase="SERVING", previous_api_container=backup_api, candidate="nivaran-api"
    )
    manifest.write_text(json.dumps(state, indent=2))
    (args.root / "current-release-sha").write_text(args.sha + "\n")
    print(
        "New API and workers serving; previous API still running for request drain and rollback."
    )


if __name__ == "__main__":
    main()
