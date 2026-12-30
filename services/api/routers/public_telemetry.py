"""Read-only public access to the approved evaluator projection."""
import asyncio
import json
import os
import re
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from domain import telemetry
from .officer import _connect

router = APIRouter(prefix="/api/public/telemetry", tags=["evaluator telemetry"])
HEADERS = {"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"}
CASE_ID = re.compile(r"GRV-\d{4}-\d{1,10}|INC-\d{4}-(?:\d{1,10}|D\d{1,9})|ANON-[A-F0-9]{32}")


def normalize_case(value: str) -> str:
    case_id = value.strip().lstrip("#").upper()
    if not CASE_ID.fullmatch(case_id):
        raise HTTPException(404, "Published case not found")
    return case_id



def read_case(case_id, after, limit, *, history=False):
    with _connect() as db:
        return telemetry.read_case(db, telemetry.published_cases(db, graph=True), case_id, after=after, limit=limit, history=history)


def cursor(value: str) -> int:
    if not re.fullmatch(r"\d{1,19}", value) or int(value) >= 2**63:
        raise HTTPException(400, "Invalid telemetry cursor")
    return int(value)


def encode_time(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError("Expected a date or datetime")


def frame(event_type, data, event_id=None):
    prefix = f"id: {event_id}\n" if event_id is not None else ""
    return prefix + f"event: {event_type}\ndata: {json.dumps(data, default=encode_time)}\n\n"


@router.get("/recent")
def recent(response: Response, limit: int = Query(25, ge=1, le=500), offset: int = Query(0, ge=0)):
    response.headers.update(HEADERS)
    with _connect() as db:
        return telemetry.recent(db, telemetry.published_cases(db, graph=True), limit, offset)


@router.get("/stream")
async def stream(request: Request, id: str = Query(max_length=65), after: str = "0"):
    case_id = normalize_case(id)
    resume = cursor(request.headers.get("last-event-id") or after)
    first = await run_in_threadpool(read_case, case_id, resume, 250)
    if first is None:
        raise HTTPException(404, "Published case not found")

    async def events():
        batch = first
        previous_context = None
        yield "retry: 3000\n\n"
        for _ in range(35):
            if await request.is_disconnected():
                return
            if batch is None:
                yield frame("revoked", {})
                return
            if batch["reset"]:
                yield frame("reset", {})
                return
            context = batch["case"]
            if context != previous_context:
                yield frame("context", context)
                previous_context = context
            for event in batch["events"]:
                yield frame("telemetry", event, event["event_id"])
            next_cursor = batch["events"][-1]["event_id"] if batch["events"] else batch["high_water"]
            yield ": keep-alive\n\n"
            await asyncio.sleep(0.15 if batch["next_cursor"] else 3)
            batch = await run_in_threadpool(read_case, case_id, int(next_cursor), 250)

    return StreamingResponse(events(), media_type="text/event-stream", headers=HEADERS)


@router.get("/{id}")
def snapshot(id: str, response: Response, after: str = "0", limit: int = Query(250, ge=1, le=500)):
    response.headers.update(HEADERS)
    result = read_case(normalize_case(id), cursor(after), limit)
    if result is None:
        raise HTTPException(404, "Published case not found")
    if result["reset"]:
        raise HTTPException(409, "Telemetry scope changed. Reload the snapshot.")
    return result
