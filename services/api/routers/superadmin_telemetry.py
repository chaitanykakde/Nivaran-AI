"""Read-only operations telemetry with an allowlisted response projection."""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from guards.officer_auth import OfficerPrincipal, require_officer
from nivaran_catalog.usage import STAGES, STATUSES
from .officer import _connect

router = APIRouter(prefix="/api/superadmin/telemetry", tags=["system telemetry"])
WINDOWS = {"1h": (timedelta(hours=1), "minute"), "24h": (timedelta(days=1), "hour"),
           "7d": (timedelta(days=7), "day"), "all": (None, "day")}
STAGE_STATS = """
    count(*) AS total_calls, avg(prompt_tokens) AS avg_prompt_tokens,
    avg(completion_tokens) AS avg_completion_tokens, avg(latency_ms) AS avg_latency_ms,
    percentile_cont(.5) WITHIN GROUP (ORDER BY latency_ms) AS p50_latency_ms,
    percentile_cont(.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_latency_ms,
    avg(cost_inr) AS avg_cost_inr, sum(cost_inr) AS total_cost_inr
"""
# One indexed draft lookup links pre-filing observations after the citizen submits.
RESOLVED = """
  SELECT e.*, coalesce(e.grievance_id,d.grievance_id) AS linked_grievance,
    coalesce(i.incident_code, recorded.incident_code,e.incident_id) AS linked_incident,
    coalesce(i.incident_id, recorded.incident_id) AS linked_incident_uuid,
    coalesce(g.routing_lane,i.routing_lane,recorded.routing_lane) AS lane,
    coalesce(e.policy_version,g.ext_metadata->>'policy_version') AS linked_policy
  FROM ai_usage_events e LEFT JOIN grievances d ON d.draft_id=e.run_id
  LEFT JOIN grievances g ON g.grievance_id=coalesce(e.grievance_id,d.grievance_id)
  LEFT JOIN incidents i ON i.incident_id=g.incident_id
  LEFT JOIN incidents recorded ON recorded.incident_id::text=e.incident_id AND i.incident_id IS NULL
"""
GROUPED = """
  SELECT coalesce(linked_grievance,linked_incident,run_id::text,'event-'||id) AS run_key, *
  FROM observations
"""


def require_admin(response: Response, principal: OfficerPrincipal = Depends(require_officer)):
    if not principal.is_super_admin:
        raise HTTPException(403, "Super Admin access required")
    response.headers["Cache-Control"] = "private, no-store"


@router.get("/summary", dependencies=[Depends(require_admin)])
def summary(window: Literal["1h", "24h", "7d", "all"] = "24h"):
    period, bucket = WINDOWS[window]
    where = "WHERE created_at >= now() - %s" if period else ""
    args = (period,) if period else ()
    with _connect(readonly=True) as db:
        totals = db.execute(f"""
            WITH observations AS ({RESOLVED} {where.replace('created_at', 'e.created_at')}),
            shared AS (
                SELECT g.grievance_id, g.incident_id,
                    count(*) OVER (PARTITION BY g.incident_id) AS member_count
                FROM grievances g
                JOIN (SELECT DISTINCT linked_incident_uuid FROM observations WHERE linked_grievance IS NULL)
                    parents ON parents.linked_incident_uuid=g.incident_id
                WHERE NOT g.is_historical
            ), attribution AS (
                SELECT linked_grievance, cost_usd, cost_inr FROM observations WHERE linked_grievance IS NOT NULL
                UNION ALL
                SELECT s.grievance_id, e.cost_usd/s.member_count, e.cost_inr/s.member_count
                FROM observations e JOIN shared s ON s.incident_id=e.linked_incident_uuid
                WHERE e.linked_grievance IS NULL
            ), measured AS (
                SELECT linked_grievance, sum(cost_usd) AS usd, sum(cost_inr) AS inr
                FROM attribution GROUP BY linked_grievance
            ), elapsed AS (
                SELECT extract(epoch FROM (g.resolved_at-g.submitted_at))*1000 AS ms
                FROM measured m JOIN grievances g ON g.grievance_id=m.linked_grievance
                WHERE g.resolved_at>=g.submitted_at
            )
            SELECT (SELECT count(*) FROM measured) AS total_grievances_processed,
                count(DISTINCT linked_incident) AS total_incidents_processed,
                (SELECT avg(usd) FROM measured) AS avg_cost_usd_per_grievance,
                (SELECT avg(inr) FROM measured) AS avg_cost_inr_per_grievance,
                sum(cost_inr) AS total_spend_inr,
                count(*) FILTER (WHERE cost_inr IS NULL) AS unpriced_events,
                (SELECT avg(ms) FROM elapsed) AS avg_e2e_latency_ms,
                (SELECT percentile_cont(.5) WITHIN GROUP (ORDER BY ms) FROM elapsed) AS p50_e2e_latency_ms,
                (SELECT percentile_cont(.95) WITHIN GROUP (ORDER BY ms) FROM elapsed) AS p95_e2e_latency_ms,
                100.0*count(*) FILTER (WHERE stage='POLICY_SHIELD' AND status='SHORT_CIRCUIT')
                    /nullif(count(*) FILTER (WHERE stage='POLICY_SHIELD' AND status IN ('SUCCESS','SHORT_CIRCUIT')),0) AS zero_llm_shield_rate_pct,
                count(*) FILTER (WHERE recovered_429) AS retries_429_recovered,
                count(*) FILTER (WHERE status='FALLBACK') AS degraded_fallbacks,
                avg(cost_inr) FILTER (WHERE stage='AGENT_1_PLANNER' AND status IN ('SUCCESS','FALLBACK')) AS planner_cost,
                avg(cost_inr) FILTER (WHERE stage='AGENT_2_JUDGE' AND status IN ('SUCCESS','FALLBACK')) AS judge_cost
            FROM observations
        """, args).fetchone()
        agents = db.execute(f"""SELECT stage,provider,model_id,{STAGE_STATS}
            FROM ai_usage_events {where} GROUP BY stage,provider,model_id ORDER BY stage,total_calls DESC""", args).fetchall()
        waterfall = db.execute(f"""SELECT stage,{STAGE_STATS}
            FROM ai_usage_events {where} GROUP BY stage ORDER BY stage""", args).fetchall()
        savings = db.execute(f"""SELECT stage,count(*) AS runs,avg(latency_ms) AS avg_latency_ms,
            count(*) FILTER (WHERE status='SHORT_CIRCUIT') AS short_circuits
            FROM ai_usage_events {where + (' AND ' if where else ' WHERE ')} provider='deterministic'
            GROUP BY stage ORDER BY stage""", args).fetchall()
        planner, judge = totals.pop("planner_cost"), totals.pop("judge_cost")
        known_savings = []
        for item in savings:
            baseline = {"POLICY_SHIELD": planner, "PHOTO_PRECHECK": judge}.get(item["stage"])
            item["avoided_cost_inr"] = item["short_circuits"] * baseline if baseline is not None else None
            if item["avoided_cost_inr"] is not None:
                known_savings.append(item["avoided_cost_inr"])
        series = db.execute(f"""SELECT date_trunc(%s,created_at) AS bucket,count(*) AS requests,
                  sum(prompt_tokens+coalesce(completion_tokens,0)) AS tokens,sum(cost_inr) AS cost_inr
            FROM ai_usage_events {where} GROUP BY 1 ORDER BY 1""", (bucket,*args)).fetchall()
        queue = db.execute("""SELECT count(*) FILTER (WHERE status='PENDING') AS queue_depth,
                    count(*) FILTER (WHERE status='FAILED') AS dlq_depth FROM outbox_events""").fetchone()
        active = db.execute("SELECT version FROM policy_active WHERE singleton").fetchone()
    return {**totals, **queue, "active_policy_version": active["version"] if active else None,
            "estimated_savings_inr": sum(known_savings) if known_savings else None,
            "agents_breakdown": agents, "pipeline_waterfall": waterfall, "deterministic_savings": savings,
            "timeseries": series}


@router.get("/runs", dependencies=[Depends(require_admin)])
def runs(limit: int = Query(25, ge=1, le=100), search: str = Query("", max_length=64),
         stage: str | None = None, status: str | None = None):
    if stage is not None and stage not in STAGES or status is not None and status not in STATUSES:
        raise HTTPException(422, "Invalid telemetry filter")
    search = search.strip().removeprefix("#").upper()
    with _connect(readonly=True) as db:
        rows = db.execute(f"""WITH observations AS ({RESOLVED}), runs AS ({GROUPED})
            SELECT run_key AS id, max(linked_policy) AS policy_version,max(lane) AS lane,
                sum(prompt_tokens+coalesce(completion_tokens,0)) AS total_tokens,
                sum(cost_inr) AS total_cost_inr,sum(latency_ms) AS total_latency_ms,
                (array_agg(status ORDER BY created_at DESC,id DESC))[1] AS status,
                max(langfuse_trace_url) AS langfuse_trace_url,max(created_at) AS created_at
            FROM runs
            WHERE (%s='' OR strpos(upper(run_key),%s)>0 OR strpos(coalesce(linked_incident,''),%s)>0)
            GROUP BY run_key
            HAVING bool_or((%s::text IS NULL OR stage=%s) AND (%s::text IS NULL OR status=%s))
            ORDER BY max(created_at) DESC LIMIT %s""", (search,search,search,stage,stage,status,status,limit)).fetchall()
    return {"runs":rows}


@router.get("/runs/{run_id}", dependencies=[Depends(require_admin)])
def run(run_id: str):
    if len(run_id) > 64:
        raise HTTPException(404, "Run not found")
    with _connect(readonly=True) as db:
        rows = db.execute(f"""WITH observations AS ({RESOLVED}), runs AS ({GROUPED})
            SELECT id,created_at,linked_grievance AS grievance_id,linked_incident AS incident_id,
                   linked_policy AS policy_version,stage,provider,model_id,prompt_tokens,cached_tokens,
                   completion_tokens,audio_seconds,cost_usd,cost_inr,latency_ms,cache_hit,status,langfuse_trace_url
            FROM runs WHERE run_key=%s OR linked_incident=%s
            ORDER BY created_at,id LIMIT 1000""", (run_id,run_id)).fetchall()
    if not rows:
        raise HTTPException(404, "Run not found")
    return {"id":run_id,"events":rows}
