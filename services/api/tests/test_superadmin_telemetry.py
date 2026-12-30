from decimal import Decimal
import os
from pathlib import Path
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from guards.officer_auth import OfficerPrincipal, require_officer
from nivaran_catalog import usage
from routers import superadmin_telemetry as admin


def test_exact_cost_and_provider_counts():
    assert usage.cost("INTAKE","deepseek",{"input":2,"cached":.5,"output":4},100,25,20) == Decimal(".0002425")
    assert usage.cost("STT","deepgram",{"audio_minute":.02},seconds=30) == Decimal(".01")
    assert usage.cost("EMBEDDING","gemini",{"input":.15},prompt=100) == Decimal(".000015")
    assert usage.cost("EMBEDDING","gemini",{},cache_hit=True) == 0
    assert usage.cost("POLICY_SHIELD","deterministic",None) == 0
    assert usage.cost("INTAKE","deepseek",None,100,25,20) is None
    assert usage.provider_counts({"usage":{"input_tokens":10,"input_tokens_details":{"cached_tokens":4},
                                            "output_tokens":2}}) == {"prompt":10,"cached":4,"completion":2}


def test_queue_failure_never_interrupts_work(monkeypatch):
    monkeypatch.setenv("DATABASE_URL","test")
    monkeypatch.setenv("NIVARAN_USAGE_TELEMETRY","1")
    class Broken:
        def submit(self, *_):
            raise RuntimeError("executor already closed")
    monkeypatch.setattr(usage,"_executor",Broken())
    for _ in range(300):
        usage.record_usage_event("STT","deepgram","nova-3",monotonic())


@pytest.fixture
def metrics(monkeypatch):
    dsn = os.getenv("NIVARAN_USAGE_TEST_DSN")
    if not dsn:
        pytest.skip("requires isolated local PostgreSQL")
    from urllib.parse import urlsplit
    import psycopg
    from psycopg import sql
    from psycopg.rows import dict_row

    assert urlsplit(dsn).hostname in {"localhost","127.0.0.1"}
    schema = "usage_test_" + uuid4().hex
    options = "-c search_path=" + schema

    def conn(*_, **__):
        return psycopg.connect(dsn,options=options,row_factory=dict_row)

    with psycopg.connect(dsn) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        with conn() as db:
            db.execute("""
                CREATE TABLE incidents(incident_id uuid PRIMARY KEY,incident_code text,routing_lane text);
                CREATE TABLE grievances(grievance_id text PRIMARY KEY,draft_id uuid,incident_id uuid,
                    routing_lane text,ext_metadata jsonb,submitted_at timestamptz,resolved_at timestamptz,is_historical boolean DEFAULT false);
                CREATE TABLE policy_active(version text,singleton boolean);
                INSERT INTO policy_active VALUES ('V4',true);
                CREATE TABLE outbox_events(status text);
                INSERT INTO outbox_events VALUES ('PENDING'),('FAILED');
            """)
            migration = Path(__file__).resolve().parents[3]/"packages/seed-data/sql/98o-ai-usage-events.sql"
            for _ in range(2):
                db.execute(migration.read_text())
        monkeypatch.setattr(admin,"_connect",conn)
        monkeypatch.setattr("nivaran_db.conn.connect",conn)
        monkeypatch.setenv("DATABASE_URL",dsn)
        monkeypatch.setenv("OFFICER_JWT_SECRET","local-usage-test-key")
        monkeypatch.setenv("NIVARAN_USAGE_TELEMETRY","1")
        monkeypatch.setenv("NIVARAN_USAGE_PRICING_JSON",'{"deepseek/deepseek-chat":{"input":2,"cached":0.5,"output":4}}')
        monkeypatch.setenv("USD_TO_INR","85")
        class Inline:
            def submit(self, job, values):
                job(values)
        monkeypatch.setattr(usage,"_executor",Inline())
        yield conn
    finally:
        with psycopg.connect(dsn) as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_actual_persistence_replay_aggregation_and_permissions(metrics):
    from psycopg.errors import RaiseException
    gid="GRV-2026-000888"
    mid=uuid4()
    with metrics() as db:
        db.execute("""INSERT INTO grievances VALUES(%s,%s,NULL,'AI_LANE',
                    '{"policy_version":"V4","email":"citizen@example.test"}',now()-interval '5 seconds',now())""",(gid,mid))
    event_key=uuid4()
    with usage.usage_context(grievance_id="citizen@example.test", trace_url="https://untrusted.test/phone"):
        for _ in range(2):
            usage.record_usage_event("INTAKE","deepseek","deepseek-chat",monotonic(), prompt=100,cached=25,
                                     completion=20,run_id=mid,event_key=event_key)
    with usage.usage_context(grievance_id=gid):
        usage.record_usage_event("POLICY_SHIELD","deterministic","",monotonic(),status="SHORT_CIRCUIT")
    with metrics() as db:
        assert db.execute("SELECT count(*) AS n FROM ai_usage_events").fetchone()["n"] == 2
    with pytest.raises(RaiseException), metrics() as db:
        db.execute("DELETE FROM ai_usage_events")

    app=FastAPI()
    app.include_router(admin.router)
    root="/api/superadmin/telemetry/"
    with TestClient(app) as client:
        for path in ("summary","runs","runs/"+gid):
            assert client.get(root+path).status_code in (401,403)
        app.dependency_overrides[require_officer] = lambda: OfficerPrincipal("id","user","OFFICER","D002",None,False)
        assert client.get(root+"summary").status_code == 403
        app.dependency_overrides[require_officer] = lambda: OfficerPrincipal("id","reader","SUPER_ADMIN_READONLY",None,None,False)
        for method in ("POST","PUT","PATCH","DELETE"):
            assert client.request(method,root+"summary").status_code == 405
        response=client.get(root+"summary?window=1h")
        assert response.status_code == 200, response.text
        data=response.json()
        assert data["total_grievances_processed"] == 1 and data["queue_depth"] == data["dlq_depth"] == 1
        assert Decimal(str(data["total_spend_inr"])) == Decimal(".0206125")
        assert data["zero_llm_shield_rate_pct"] == 100
        assert data["avg_e2e_latency_ms"] == 5000
        assert response.headers["Cache-Control"] == "private, no-store"
        runs=client.get(root+"runs",params={"stage":"INTAKE","search":"#"+gid}).json()["runs"]
        assert len(runs)==1 and runs[0]["id"]==gid and runs[0]["total_tokens"]==120
        response=client.get(root+"runs/"+gid)
        assert len(response.json()["events"])==2
        assert "citizen@example.test" not in response.text and "untrusted.test" not in response.text


def test_free_checks_do_not_dilute_average_grievance_cost(metrics):
    paid, free = "GRV-2026-000901", "GRV-2026-000902"
    with metrics() as db:
        for gid in (paid, free):
            db.execute("INSERT INTO grievances(grievance_id,draft_id) VALUES (%s,%s)", (gid, uuid4()))
    with usage.usage_context(grievance_id=free):
        usage.record_usage_event("SLA_WATCHDOG", "deterministic", "", monotonic())
    # Watchdog-only runs stay out of the default list but remain searchable.
    assert free not in [row["id"] for row in admin.runs(25, "", None, None)["runs"]]
    assert free in [row["id"] for row in admin.runs(25, "", "SLA_WATCHDOG", None)["runs"]]
    data = admin.summary("1h")
    assert data["total_grievances_processed"] == 1
    assert data["avg_cost_inr_per_grievance"] is None and data["grievances_with_priced_usage"] == 0
    with usage.usage_context(grievance_id=paid):
        usage.record_usage_event("INTAKE", "deepseek", "deepseek-chat", monotonic(),
                                 prompt=100, cached=25, completion=20)
    data = admin.summary("1h")
    assert data["grievances_with_priced_usage"] == 1
    assert data["avg_cost_inr_per_grievance"] == data["total_spend_inr"] > 0
    with usage.usage_context(grievance_id=paid):
        usage.record_usage_event("EMBEDDING", "gemini", "gemini-embedding-001", monotonic())
    partial = admin.summary("1h")
    assert partial["avg_cost_inr_per_grievance"] == data["avg_cost_inr_per_grievance"]
    assert partial["unpriced_events"] == 1


def test_provider_hook_records_an_observed_response_and_recovered_quota(monkeypatch):
    import httpx

    observations = []
    monkeypatch.setattr(usage, "record_usage_event", lambda *args, **kwargs: observations.append((args, kwargs)))
    request = httpx.Request("POST", "https://example.test")
    rejected = httpx.Response(429, request=request)
    reply = httpx.Response(200, request=request, json={
        "model": "deepseek-chat", "usage": {"prompt_tokens": 40, "completion_tokens": 12, "prompt_cache_hit_tokens": 10},
        "choices": [{"message": {"content": "Private test response"}}],
    })

    def transport():
        try:
            rejected.raise_for_status()
        except httpx.HTTPStatusError as exc:
            usage.provider_attempt_failed(exc)
        return reply

    assert usage.observe_provider("INTAKE", "deepseek", "deepseek-chat", transport) is reply
    args, details = observations.pop()
    assert args[:3] == ("INTAKE", "deepseek", "deepseek-chat")
    assert (details["prompt"], details["cached"], details["completion"]) == (40, 10, 12)
    assert details["recovered_429"] and details["status"] == "SUCCESS"
    assert "Private test response" not in str(details)


def test_published_rates_apply_to_existing_unpriced_rows(metrics, monkeypatch):
    monkeypatch.delenv("NIVARAN_USAGE_PRICING_JSON")
    monkeypatch.delenv("USD_TO_INR")
    draft_id = uuid4()
    with usage.usage_context(run_id=draft_id):
        usage.record_usage_event("INTAKE", "deepseek", "deepseek-ai/deepseek-v4.1-flash-1214",
                                 monotonic(), prompt=3327, cached=2560, completion=337)
        usage.record_usage_event("EMBEDDING", "gemini", "gemini-embedding-001", monotonic(), prompt=1000)
        usage.record_usage_event("STT", "deepgram", "nova-3:multi:recorded:keyterm", monotonic(), seconds=30)
        usage.record_usage_event("STT", "deepgram", "nova-3:multi:live", monotonic(), seconds=30)
        usage.record_usage_event("STT", "deepgram", "nova-3", monotonic(), seconds=30)
        usage.record_usage_event("EMBEDDING", "gemini", "gemini-embedding-001", monotonic())
    result = admin.summary("all")
    assert result["provider_calls"] == result["total_observations"] == 6
    assert result["total_grievances_processed"] == 0
    assert result["known_tokens"] == 4664
    assert result["unpriced_events"] == 2
    assert result["total_spend_usd"] == Decimal(".00650233")
    assert result["total_spend_inr"] == Decimal(".00650233") * Decimal("92.84")
    assert result["timeseries"][0]["cost_inr"] == result["total_spend_inr"]
    assert result["timeseries_bucket"] == "hour"
    totals = {row["model_id"]: row for row in result["agents_breakdown"]}
    assert totals["gemini-embedding-001"]["total_prompt_tokens"] == 1000
    assert totals["deepseek-ai/deepseek-v4.1-flash-1214"]["total_completion_tokens"] == 337
    events = admin.run(str(draft_id))["events"]
    assert len(events) == 6
    assert events[0]["cost_usd"] == Decimal(".00020233")
    assert events[0]["pricing_source"] == "https://deploy.com/pricing"
    assert events[-1]["pricing_basis"] == "UNAVAILABLE"
    assert events[-2]["cost_usd"] is None
    with metrics() as db:
        assert db.execute("SELECT count(*) AS n FROM ai_usage_events WHERE cost_usd IS NOT NULL").fetchone()["n"] == 0


def test_embedding_and_speech_costs_are_measured(metrics, monkeypatch):
    import httpx
    from domain import deepgram_speech
    monkeypatch.delenv("NIVARAN_USAGE_PRICING_JSON")
    monkeypatch.delenv("USD_TO_INR")
    embed = lambda: httpx.Response(200, json={"embedding": {"values": [1]}})
    usage.observe_provider("EMBEDDING", "gemini", "gemini-embedding-001", embed, count_prompt=lambda: 1000)
    assert admin.summary("1h")["total_spend_usd"] == Decimal(".00015")

    def broken():
        raise RuntimeError("counter down")
    assert usage.observe_provider("EMBEDDING", "gemini", "gemini-embedding-001", embed, count_prompt=broken)
    assert admin.summary("1h")["unpriced_events"] == 1

    monkeypatch.setattr(deepgram_speech, "_headers", dict)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(200, content=b"audio"))
    deepgram_speech.synthesize("x" * 100, "en")
    data = admin.summary("1h")
    assert data["total_spend_usd"] == Decimal(".00465") and data["unpriced_events"] == 1
