"""Nivaran AI Part 1 API.

Front door for Web/App-first grievance intake. Wires the intake-session lifecycle
and public grievance routes; WhatsApp, LangGraph, SSE, SQS workers and officer
RBAC are parked for Part 2+.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from domain.draft_service import DraftServiceError
from routers import admin, agent, grievances, intake

app = FastAPI(title="Nivaran AI API", version="0.1.0")


@app.get("/health")
def health():
    return {"status": "ok", "service": "api", "part": 1}


@app.exception_handler(DraftServiceError)
async def _draft_service_error_handler(request: Request, exc: DraftServiceError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


app.include_router(intake.router)
app.include_router(grievances.router)
app.include_router(agent.router)
app.include_router(admin.router)
