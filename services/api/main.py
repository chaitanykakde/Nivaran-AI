"""Nivaran AI Part 1 API.

Front door for Web/App-first grievance intake. Wires the intake-session lifecycle
and public grievance routes; WhatsApp, LangGraph, SSE, SQS workers and officer
RBAC are parked for Part 2+.
"""

import os

import catalog_path  # noqa: F401
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

def prepare_live_policy():
    """Finish a registry-only activation before constructing intake/catalog readers."""
    from nivaran_catalog.live_policy import enabled
    if enabled():
        from nivaran_db.conn import connect
        from services.tools.policy_runtime import apply_active
        with connect() as db:
            apply_active(db)


prepare_live_policy()

from domain.draft_service import DraftServiceError
from guards.ratelimit import RateLimitMiddleware
from routers import admin, agent, attachments, citizen, grievances, incident_desks, intake, officer, official_notices, reference, speech, public_ai_logs, public_telemetry
from routers import policies, escalations, recovery, superadmin_telemetry

app = FastAPI(title="Nivaran AI API", version="0.1.0")

# Per-IP rate limiting (protects the public LLM endpoints / credits).
app.add_middleware(RateLimitMiddleware)

# CORS: allow browser clients (apps/mobile Flutter web) to call the API. Auth is header/query
# token based (no cookies), so a wildcard origin is safe here. Restrict in prod
# by setting CORS_ALLOW_ORIGINS to a comma-separated list of allowed origins.
_cors_origins = [o.strip() for o in os.environ.get("CORS_ALLOW_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    expose_headers=["Retry-After"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok", "service": "api", "part": 1, **({"build":os.environ["NIVARAN_RELEASE_SHA"]} if os.getenv("NIVARAN_RELEASE_SHA") else {})}


@app.exception_handler(DraftServiceError)
async def _draft_service_error_handler(request: Request, exc: DraftServiceError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


app.include_router(intake.router)
app.include_router(intake.alias_router)
app.include_router(attachments.router)
app.include_router(grievances.router)
app.include_router(citizen.router)
app.include_router(agent.router)
app.include_router(admin.router)
app.include_router(incident_desks.router)
app.include_router(officer.router)
app.include_router(official_notices.router)
app.include_router(policies.router)
app.include_router(escalations.router)
app.include_router(recovery.router)
app.include_router(reference.router)
app.include_router(speech.router)
app.include_router(public_ai_logs.router)
app.include_router(public_telemetry.router)
app.include_router(superadmin_telemetry.router)
