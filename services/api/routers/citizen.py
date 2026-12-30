"""Citizen authentication + self-service grievance access (/api/citizen).

Registered citizens can sign up, log in, reset their password, view their own
grievances, and confirm/dispute WITHOUT the one-time receipt_token. Anonymous
citizens are unaffected and keep tracking/confirming via the tracking number
(grievance_id + receipt_token) on the public /api/grievances routes.

Security:
  * Passwords hashed with PBKDF2-SHA256 (packages/db/nivaran_db/passwords.py).
  * Reset/verify tokens stored hashed, 30-min expiry, single-use (citizen_store).
  * Citizen JWT scope is separate from the officer token (guards/citizen_auth).
  * Generic errors on login/reset — no account enumeration. Tokens never logged.
  * signup/login/reset are rate-limited per IP.
"""

from __future__ import annotations

import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import Query, APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

import catalog_path  # noqa: F401
from nivaran_contracts import generate_token
from nivaran_db.passwords import hash_password, verify_password

from deps import get_repo, get_service
from domain.citizen_store import get_citizen_store
from domain.draft_service import DraftServiceError
from domain.notifier import get_notifier
from domain.citizen_auth import (
    CitizenPrincipal,
    enforce_rate_limit,
    issue_token,
    require_citizen,
)

router = APIRouter(prefix="/api/citizen", tags=["citizen"])

_RESET_TTL = timedelta(minutes=int(os.environ.get("CITIZEN_RESET_TTL_MINUTES", "30")))
_VERIFY_TTL = timedelta(hours=int(os.environ.get("CITIZEN_VERIFY_TTL_HOURS", "24")))

# Pragmatic email check (email-validator is not a dependency here).
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _validate_email(email: str) -> str:
    email = _normalize_email(email)
    if not email or len(email) > 254 or not _EMAIL_RE.match(email):
        raise DraftServiceError("A valid email address is required", 422)
    return email


def _validate_password(password: str) -> None:
    # Minimum viable strength: >=8 chars with at least one letter and one digit.
    if not isinstance(password, str) or len(password) < 8 or len(password) > 200:
        raise DraftServiceError("Password must be 8-200 characters", 422)
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise DraftServiceError("Password must contain at least one letter and one digit", 422)


# --- request/response models ---------------------------------------------


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    password: str


class WebsiteSignupRequest(SignupRequest):
    full_name: str = Field(max_length=120)
    mobile_number: str = Field(max_length=32)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    password: str


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str


class ResetConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str
    new_password: str


class VerifyConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str


class ClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receipt_token: str = Field(min_length=1)


# --- endpoints ------------------------------------------------------------


@router.post("/signup")
def signup(req: SignupRequest, request: Request) -> dict:
    enforce_rate_limit("signup", request)
    return _create_account(req)


@router.post("/signup/web")
def signup_web(req: WebsiteSignupRequest, request: Request) -> dict:
    enforce_rate_limit("signup", request)
    full_name = " ".join(req.full_name.split())
    if not any(char.isalpha() for char in full_name) or any(
        unicodedata.category(char).startswith("C") for char in full_name
    ):
        raise DraftServiceError("Enter your full name", 422)
    mobile = re.sub(r"[ ().-]", "", req.mobile_number.strip())
    if re.fullmatch(r"[6-9][0-9]{9}", mobile):
        mobile = "+91" + mobile
    elif re.fullmatch(r"91[6-9][0-9]{9}", mobile):
        mobile = "+" + mobile
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", mobile) or (
        mobile.startswith("+91") and not re.fullmatch(r"\+91[6-9][0-9]{9}", mobile)
    ):
        raise DraftServiceError("Enter a valid mobile number with its country code if needed", 422)
    return _create_account(req, full_name=full_name, mobile_number=mobile)


def _create_account(
    req: SignupRequest, *, full_name: str | None = None, mobile_number: str | None = None,
) -> dict:
    email = _validate_email(req.email)
    _validate_password(req.password)
    store = get_citizen_store()
    try:
        account = store.create(email, hash_password(req.password), full_name=full_name, mobile_number=mobile_number)
    except ValueError:
        # Explicit for signup so the client can prompt "log in instead".
        raise DraftServiceError("An account with that email already exists", 409)

    # Optional email verification: generate a hashed, single-use token and hand
    # the raw value to the pluggable Notifier (delivery deferred — no email sent).
    raw_verify = generate_token()
    store.add_token(account.citizen_id, "EMAIL_VERIFY", raw_verify, _now() + _VERIFY_TTL)
    get_notifier().send(
        "EMAIL_VERIFY",
        recipient_ref=account.citizen_id,
        context={"verify_token": raw_verify, "email": account.email},
    )
    return {"citizen_id": account.citizen_id, "email": account.email, "is_verified": account.is_verified}


@router.post("/login")
def login(req: LoginRequest, request: Request) -> dict:
    enforce_rate_limit("login", request, extra=_normalize_email(req.email))
    store = get_citizen_store()
    account = store.get_by_email(_normalize_email(req.email))
    # Constant-ish work + generic error: never reveal whether the email exists.
    ok = account is not None and verify_password(req.password, account.password_hash)
    if not ok:
        raise DraftServiceError("Invalid email or password", 401)
    token, exp = issue_token(account)
    return {
        "token": token,
        "token_type": "bearer",
        "expires_at": datetime.fromtimestamp(exp, tz=timezone.utc).isoformat(),
        "citizen_id": account.citizen_id,
        "email": account.email,
    }


@router.post("/logout")
def logout(principal: CitizenPrincipal = Depends(require_citizen)) -> dict:
    # Stateless JWT (matches the officer model): the client discards the token.
    # Sessions are force-invalidated server-side only on password reset.
    return {"ok": True}


@router.post("/password-reset/request")
def password_reset_request(req: ResetRequest, request: Request) -> dict:
    enforce_rate_limit("reset", request, extra=_normalize_email(req.email))
    store = get_citizen_store()
    account = store.get_by_email(_normalize_email(req.email))
    if account is not None:
        raw_reset = generate_token()
        store.add_token(account.citizen_id, "PASSWORD_RESET", raw_reset, _now() + _RESET_TTL)
        get_notifier().send(
            "PASSWORD_RESET",
            recipient_ref=account.citizen_id,
            context={"reset_token": raw_reset, "email": account.email},
        )
    # Always 200 — do not leak whether the email is registered.
    return {"ok": True, "detail": "If that email is registered, a reset link has been sent."}


@router.post("/password-reset/confirm")
def password_reset_confirm(req: ResetConfirmRequest, request: Request) -> dict:
    enforce_rate_limit("reset", request)
    _validate_password(req.new_password)
    store = get_citizen_store()
    citizen_id = store.consume_token("PASSWORD_RESET", req.token)
    if citizen_id is None:
        # Generic: expired, already used, or never valid — all look the same.
        raise DraftServiceError("Invalid or expired reset token", 400)
    # set_password also bumps token_version -> every outstanding JWT is invalidated.
    store.set_password(citizen_id, hash_password(req.new_password))
    # Belt-and-suspenders: drop any other outstanding reset tokens for this account.
    store.invalidate_tokens(citizen_id, "PASSWORD_RESET")
    return {"ok": True, "detail": "Password updated. Please log in again."}


@router.post('/verify-email/request')
def resend_verification(request: Request, principal: CitizenPrincipal = Depends(require_citizen)) -> dict:
    enforce_rate_limit('reset', request, extra=principal.citizen_id)
    store = get_citizen_store()
    account = store.get_by_id(principal.citizen_id)
    if account is not None and not account.is_verified:
        token = generate_token()
        store.invalidate_tokens(account.citizen_id, 'EMAIL_VERIFY')
        store.add_token(account.citizen_id, 'EMAIL_VERIFY', token, _now() + _VERIFY_TTL)
        get_notifier().send('EMAIL_VERIFY', recipient_ref=account.citizen_id, context={'verify_token': token})
    return {'ok': True, 'detail': 'Check your inbox for verification instructions.'}


@router.post("/verify-email/confirm")
def verify_email_confirm(req: VerifyConfirmRequest) -> dict:
    store = get_citizen_store()
    citizen_id = store.consume_token("EMAIL_VERIFY", req.token)
    if citizen_id is None:
        raise DraftServiceError("Invalid or expired verification token", 400)
    store.mark_verified(citizen_id)
    return {"ok": True, "is_verified": True}


@router.get("/me")
def me(principal: CitizenPrincipal = Depends(require_citizen)) -> dict:
    account = get_citizen_store().get_by_id(principal.citizen_id)
    if account is None:
        raise DraftServiceError("Account not found", 404)
    return {
        "citizen_id": account.citizen_id,
        "email": account.email,
        "is_verified": account.is_verified,
        "created_at": account.created_at.isoformat() if account.created_at else None,
    }


@router.get("/drafts")
def account_drafts(principal: CitizenPrincipal = Depends(require_citizen)) -> dict:
    list_drafts = getattr(get_repo(), "account_drafts", None)
    return {"drafts": list_drafts(principal.citizen_id) if list_drafts else []}


@router.post("/drafts/{draft_id}/resume")
def reopen_account_draft(draft_id: UUID, principal: CitizenPrincipal = Depends(require_citizen)):
    reopen = getattr(get_repo(), "reopen_account_draft", None)
    token = generate_token()
    draft = reopen(principal.citizen_id, str(draft_id), token) if reopen else None
    if draft is None:
        raise DraftServiceError("Saved draft not found or expired", 404)
    return get_service().resume(draft).model_copy(update={"stream_token": token})


@router.get("/grievances")
def my_grievances(
    principal: CitizenPrincipal = Depends(require_citizen),
    limit: int | None = Query(None, ge=1, le=100), offset: int = Query(0, ge=0),
) -> dict:
    repo = get_repo()
    items = []
    for g in repo.list_grievances_by_citizen(principal.citizen_id, limit=limit, offset=offset):
        items.append(
            {
                "grievance_id": g.grievance_id,
                "status": getattr(g.status, "value", g.status),
                "category_id": g.category_id,
                "category_label": g.category_label,
                "dispute_count": g.dispute_count,
                "responsible_department_id": g.responsible_department_id,
                "broad_location_taluka": g.broad_location_taluka,
                "priority": getattr(g.priority, "value", g.priority),
                "scrubbed_summary": g.scrubbed_summary,
                "submitted_at": g.submitted_at.isoformat() if getattr(g, "submitted_at", None) else None,
            }
        )
    total = repo.count_grievances_by_citizen(principal.citizen_id) if limit is not None else len(items)
    return {"grievances": items, "total": total}


@router.post("/grievances/{grievance_id}/claim")
def claim_grievance(
    grievance_id: str,
    req: ClaimRequest,
    principal: CitizenPrincipal = Depends(require_citizen),
) -> dict:
    """Link a past anonymous grievance to the logged-in citizen after verifying
    its one-time receipt_token."""
    repo = get_repo()
    g = repo.get_grievance(grievance_id)
    if g is None:
        raise DraftServiceError("Grievance not found", 404)
    if not repo.verify_receipt(grievance_id, req.receipt_token):
        raise DraftServiceError("Invalid receipt_token", 403)
    existing = getattr(g, "citizen_id", None)
    if existing and existing != principal.citizen_id:
        raise DraftServiceError("Grievance already linked to another account", 409)

    if not repo.link_grievance_citizen(grievance_id, principal.citizen_id):
        raise DraftServiceError("Grievance already linked to another account", 409)
    return {"ok": True, "grievance_id": grievance_id, "citizen_id": principal.citizen_id}


__all__ = ["router"]
