"""Authorized policy configuration imports. Never ingest citizen/test records."""
from __future__ import annotations

import os
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import StringConstraints
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from domain.incident_desk import central
from guards.officer_auth import OfficerPrincipal, require_officer
from nivaran_catalog.policy_snapshots import (
    CONFIG_FILES, MAX_FILE_BYTES, VERSION_PATTERN, PolicyIssue, SnapshotValidation, next_policy_version,
    snapshot_csv, validate_snapshot,
)
from nivaran_db import policy_store
from .officer import _connect

router = APIRouter(prefix="/api/officer/policies", tags=["policy snapshots"])
Principal = Annotated[OfficerPrincipal, Depends(require_officer)]
Version = Annotated[str, StringConstraints(pattern=VERSION_PATTERN)]


def access(principal: OfficerPrincipal, *, write=False):
    central(principal, write=write)
    if os.getenv("NIVARAN_POLICY_UPDATES", "0") != "1":
        raise HTTPException(404, "Policy updates are disabled")


def store_import(validation, principal):
    with _connect() as db:
        result = policy_store.stage_snapshot(db, validation, principal.user_id)
    # Return after committing so rejected-import reports survive an HTTP error.
    status = 200 if result["outcome"] == "VALIDATED" else 409 if result["outcome"] == "CONFLICT" else 422
    return JSONResponse(result, status_code=status)


@router.post("/import")
async def import_snapshot(p: Principal, version: Version = Form(...), files: list[UploadFile] = File(...)):
    access(p, write=True)
    names = [file.filename for file in files]
    if len(names) != 4 or len(set(names)) != 4 or set(names) != set(CONFIG_FILES):
        validation = SnapshotValidation(version, None, (PolicyIssue(
            "snapshot", None, None, "file_set", "Upload exactly one copy of each of the four configuration files; no test cases or history."),))
    else:
        contents = {file.filename: await file.read(MAX_FILE_BYTES + 1) for file in files}
        validation = await run_in_threadpool(validate_snapshot, version, contents)
    return await run_in_threadpool(store_import, validation, p)


@router.post("/prepare")
def prepare_next_policy(p: Principal, files: list[UploadFile] = File(...),
                        expected_active: str = Form(default="")):
    access(p, write=True)
    replacements = {}
    for file in files:
        if file.filename not in CONFIG_FILES or file.filename in replacements:
            raise HTTPException(422, "Supply at most one copy of each recognized configuration CSV.")
        replacements[file.filename] = file.file.read(MAX_FILE_BYTES + 1)
    with _connect() as db:
        db.execute("SELECT 1 FROM policy_active WHERE singleton FOR UPDATE")
        active = policy_store.current_policy(db)
        if (active["version"] or "") != expected_active:
            raise HTTPException(409, "Active policy changed. Refresh before preparing a new version.")
        version = next_policy_version(active["version"])
        inherited = snapshot_csv(active["document"]) if active["document"] and int(version[1:]) >= 5 else {}
        result = policy_store.stage_snapshot(db, validate_snapshot(version, {**inherited, **replacements}), p.user_id)
    status = {"VALIDATED": 200, "CONFLICT": 409, "REJECTED": 422}[result["outcome"]]
    return JSONResponse(result, status_code=status)


class ActivatePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    checksum: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_active_version: Version | None = Field(..., description="null for the unchanged legacy catalog")


@router.post("/{version}/activate")
def activate(version: Version, request: ActivatePolicy, p: Principal):
    access(p, write=True)
    try:
        with _connect() as db:
            result = policy_store.activate_snapshot(db, version, request.checksum, request.expected_active_version, p.user_id)
            from services.tools.policy_runtime import apply_active
            application = apply_active(db)
            if application is not None:
                result.update(policy_store.current_policy(db))
                result["application"] = application
            return result
    except policy_store.PolicyNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except policy_store.PolicyConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/active")
def active(p: Principal):
    access(p)
    with _connect(readonly=True) as db:
        return policy_store.current_policy(db)


@router.get("/history")
def history(p: Principal, limit: int = Query(50, ge=1, le=100)):
    access(p)
    with _connect(readonly=True) as db:
        return policy_store.history(db, limit)


@router.get("/{version}/preview")
def preview(version: Version, p: Principal):
    access(p)
    try:
        with _connect(readonly=True) as db:
            return policy_store.preview_snapshot(db, version)
    except policy_store.PolicyNotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/{version}")
def snapshot(version: Version, p: Principal):
    access(p)
    try:
        with _connect(readonly=True) as db:
            return policy_store.get_snapshot(db, version)
    except policy_store.PolicyNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
