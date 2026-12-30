"""Own a disposable schema and loopback API, without inheriting live credentials."""

import importlib.util
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]


class LocalWorkflowLab:
    def __init__(
        self, dsn, output, *, remote_schema=False, browser=True, live_models=False
    ):
        dsn = dsn.replace("postgresql+psycopg://", "postgresql://")
        try:
            info = conninfo_to_dict(dsn)
        except psycopg.ProgrammingError:
            raise ValueError("Invalid database connection configuration") from None
        if remote_schema and os.getenv("NIVARAN_ALLOW_REMOTE_ACCEPTANCE") != "1":
            raise ValueError("Explicit remote-schema acceptance flag required")
        if not remote_schema and (
            info.get("host") not in {"127.0.0.1", "localhost", "::1"}
            or info.get("dbname") != "nivaran_policy_test"
        ):
            raise ValueError(
                "Use only the loopback nivaran_policy_test fixture database"
            )
        if live_models and os.getenv("NIVARAN_LIVE_MODEL_TEST") != "1":
            raise ValueError("Explicit live-model test flag required")
        self.live_models = live_models
        self.browser = browser
        self.base = dsn
        self.output = Path(output).resolve()
        self.output.mkdir(parents=True, exist_ok=True)
        self.schema = "workflow_acceptance_" + uuid4().hex
        self.dsn = make_conninfo(dsn, options=f"-c search_path={self.schema},public")
        self.password = secrets.token_urlsafe(24)
        self.timings = []
        self.results = []
        self.frontends = []
        self.frontend_logs = []
        self.process = None
        self.http = None
        self.report(passed=False)
        paths = [
            ".",
            "services/api",
            "packages/contracts",
            "packages/catalog",
            "packages/db",
            "packages/resolution",
            "packages/seed-data",
            "scripts",
        ]
        self.env = {
            k: os.environ[k]
            for k in ["PATH", "HOME", "TMPDIR", "LANG"]
            if k in os.environ
        }
        self.env.update(
            DATABASE_URL=self.dsn,
            CATALOG_DATABASE_URL=self.dsn,
            NIVARAN_DB_PERSIST="1",
            NIVARAN_POLICY_RUNTIME="1",
            NIVARAN_POLICY_UPDATES="1",
            NIVARAN_ESCALATION="1",
            NIVARAN_DURABLE_INTAKE="1",
            NIVARAN_WORKFLOW_REVIEW="1",
            NIVARAN_INCIDENT_DESKS="1",
            NIVARAN_AGENT_WORKFLOW="1",
            NIVARAN_USE_AGENT="1",
            NIVARAN_LOCAL_SUBMISSION_OUTBOX="1",
            LLM_PROVIDER="mock",
            EMBEDDING_PROVIDER="mock",
            EMBEDDING_REQUIRE_NEURAL="0",
            LANGFUSE_ENABLED="0",
            NIVARAN_GEOCODER="off",
            CITIZEN_EMAIL_ENABLED="0",
            WORKER_SQS_ENABLED="0",
            DEMO_RESOLUTION_ENABLED="1",
            NIVARAN_OFFICIAL_NOTICES="1",
            NIVARAN_OFFICIAL_NOTICES_AUTO_RESOLVE="1",
            STORAGE_BACKEND="local",
            LOCAL_UPLOAD_DIR=str(self.output / "uploads"),
            RATE_LIMIT_PER_MIN="1000000",
            OFFICER_JWT_SECRET=secrets.token_hex(32),
            CITIZEN_JWT_SECRET=secrets.token_hex(32),
            OFFICER_SEED_PASSWORD=self.password,
            RESOLVING_OFFICER_SEED_PASSWORD=self.password,
            PYTHONPATH=os.pathsep.join(str(ROOT / p) for p in paths),
        )

        if live_models:
            allowed = {
                "DEEPSEEK_API_KEY",
                "DEEPSEEK_API_KEYS",
                "DEEPSEEK_API_KEY_BACKUP",
                "DEEPSEEK_BASE_URL",
                "DEEPSEEK_MODEL",
                "DEEPSEEK_THINKING",
                "DEEPSEEK_VISION_MODEL",
                "GEMINI_API_KEY",
                "GEMINI_API_KEYS",
                "GEMINI_API_KEY_BACKUP",
                "GEMINI_API_KEY_2",
                "GOOGLE_API_KEY",
                "GEMINI_MODEL",
                "GEMINI_VISION_MODEL",
                "NIVARAN_PLANNER_MODEL",
                "NIVARAN_JUDGE_MODEL",
                "NIVARAN_PLANNER_TIMEOUT_S",
                "NIVARAN_JUDGE_TIMEOUT_S",
            }
            self.env.update(
                {key: os.environ[key] for key in allowed if key in os.environ}
            )
            self.env.update(
                LLM_PROVIDER=os.getenv("LLM_PROVIDER", "deepseek"),
                NIVARAN_MODEL_METRICS_FILE=str(self.output / "model-metrics.jsonl"),
            )
            (self.output / "model-metrics.jsonl").unlink(missing_ok=True)

    def connect(self):
        return psycopg.connect(self.dsn, row_factory=dict_row)

    def __enter__(self):
        # This verifier runs in its own process. Clear live model/cloud credentials.
        os.environ.clear()
        os.environ.update(self.env)
        for path in self.env["PYTHONPATH"].split(os.pathsep):
            sys.path.insert(0, path)
        with psycopg.connect(self.base, autocommit=True) as db:
            db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
        try:
            with self.connect() as db:
                for file in sorted((ROOT / "packages/seed-data/sql").glob("*.sql")):
                    if file.name.startswith("99-"):
                        continue
                    text = file.read_text()
                    if file.name == "44-officer-accounts.sql":
                        text = text.split(
                            "-- Read-only role for Super Admin analytics."
                        )[0]
                    db.execute(text)
            import seed

            seed.seed_database(ROOT / "packages/seed-data/csv", self.dsn)
            # Reserve a free loopback port; only this verifier uses the resulting server.
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            self.url = f"http://127.0.0.1:{port}"
            self.log = (self.output / "api.log").open("w")
            self.process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "workflow_checks.live_api:app" if self.live_models else "main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                cwd=ROOT / "services/api",
                env=self.env,
                stdout=self.log,
                stderr=subprocess.STDOUT,
            )
            self.http = httpx.Client(base_url=self.url, timeout=45, trust_env=False)
            for _ in range(100):
                if self.process.poll() is not None:
                    raise RuntimeError("Fixture API exited; inspect private API log")
                try:
                    if self.http.get("/health").status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Fixture API readiness timeout")
            self.central = self.login("resolver")
            self.admin = self.login("superadmin")
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *args):
        if args and args[0] is not None:
            self.report(passed=False)
        import signal

        for process in self.frontends:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=10)
            except ProcessLookupError:
                pass
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        for log in self.frontend_logs:
            log.close()
        if self.http:
            self.http.close()
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if hasattr(self, "log"):
            self.log.close()
        with psycopg.connect(self.base, autocommit=True) as db:
            db.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(
                    sql.Identifier(self.schema)
                )
            )

    def call(self, method, path, status=200, **kwargs):
        start = time.perf_counter()
        response = self.http.request(method, path, **kwargs)
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        self.timings.append(
            {
                "method": method,
                "endpoint": path,
                "status": response.status_code,
                "milliseconds": elapsed,
            }
        )
        if response.status_code != status:
            raise AssertionError(
                (method, path, response.status_code, response.text[:1200])
            )
        return response.json()

    def login(self, user, password=None):
        r = self.call(
            "POST",
            "/api/officer/login",
            json={"username": user, "password": password or self.password},
        )
        return {"Authorization": "Bearer " + r["token"]}

    def check(self, label, **details):
        self.results.append({"check": label, "passed": True, **details})
        print("PASS " + label, flush=True)

    def worker(self, name):
        folder = ROOT / "services" / name
        sys.path.insert(0, str(folder))
        try:
            spec = importlib.util.spec_from_file_location(
                "acceptance_" + name, folder / "worker.py"
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        finally:
            # These CLI workers lazily import sibling modules during execution.
            if str(folder) not in sys.path:
                sys.path.insert(0, str(folder))

    def enrich(self, gid):
        worker = self.worker("enrichment-worker")
        with self.connect() as db:
            event = db.execute(
                "SELECT event_id,payload FROM outbox_events WHERE aggregate_id=%s AND event_type='grievance.submitted'",
                (gid,),
            ).fetchone()
            worker._get_local_pipeline().process_event(
                db,
                worker.parse_event(json.dumps(event["payload"])),
                message_id=str(event["event_id"]),
            )

    def portals(self, version):
        if not self.browser:
            return
        if not self.frontends:
            urls = {}
            for app in ("admin", "web"):
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    port = sock.getsockname()[1]
                log = (self.output / (app + ".log")).open("w")
                self.frontend_logs.append(log)
                env = {
                    **self.env,
                    "VITE_API_BASE": self.url,
                    "NIVARAN_LOCAL_API": self.url,
                    "VITE_INCIDENT_DESKS": "true",
                }
                child = subprocess.Popen(
                    [
                        "npm",
                        "run",
                        "dev",
                        "--",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(port),
                    ],
                    cwd=ROOT / "apps" / app,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                self.frontends.append(child)
                urls[app] = f"http://127.0.0.1:{port}"
                for _ in range(100):
                    try:
                        if httpx.get(urls[app], trust_env=False).status_code == 200:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(0.1)
                else:
                    raise RuntimeError("Fixture frontend did not become ready")
            self.frontend_urls = urls
        subjects = [{"username": "resolver", "password": self.password}]
        if version == "V4":
            from services.tools.department_staffing import provision

            with self.connect() as db:
                new = provision(db, "D002")
            self.staff_passwords = {r["username"]: r["password"] for r in new}
            subjects.append({"username": "officer.d002", "password": self.password})
            subjects.extend(
                {"username": row["username"], "password": row["password"]}
                for row in new
                if row["department_level"] != "DUTY"
            )
        payload = {
            "api": self.url,
            "admin": self.frontend_urls["admin"],
            "citizen": self.frontend_urls["web"],
            "subjects": subjects,
            "version": version,
            "categories": {"V2": 40, "V3": 50, "V4": 60}[version],
        }
        subprocess.run(
            ["node", str(ROOT / "scripts/workflow_checks/portals.mjs")],
            input=json.dumps(payload),
            text=True,
            check=True,
            cwd=ROOT,
            env=self.env,
        )
        self.check(
            "Real citizen/Addressal portals reflect "
            + version
            + "; department role portals checked at V4"
        )

    def model_metrics(self):
        path = self.output / "model-metrics.jsonl"
        return (
            [json.loads(line) for line in path.read_text().splitlines()]
            if path.exists()
            else []
        )

    def report(self, *, passed=True):
        (self.output / "report.json").write_text(
            json.dumps(
                {
                    "scope": "Isolated real HTTP/database/workers with real model calls"
                    if self.live_models
                    else "Isolated real HTTP/database/workers; deterministic model fixtures; zero live LLM calls",
                    "models": self.model_metrics() if self.live_models else [],
                    "checks": self.results,
                    "requests": self.timings,
                    "passed": passed,
                },
                indent=2,
            )
        )
