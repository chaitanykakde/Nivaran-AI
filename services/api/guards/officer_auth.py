"""Officer login tokens (HMAC) backed by officer_accounts when Postgres is on."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass

from fastapi import Header, HTTPException

import catalog_path  # noqa: F401
from nivaran_db.passwords import verify_password


@dataclass(frozen=True)
class OfficerPrincipal:
    user_id: str
    username: str
    role: str
    department_id: str | None
    taluka_scope: str | None
    can_view_sensitive: bool
    department_level: str = "DUTY"

    @property
    def is_super_admin(self) -> bool:
        return self.role in ("SUPER_ADMIN", "SUPER_ADMIN_READONLY")

    @property
    def is_resolving_officer(self) -> bool:
        return self.role == "RESOLVING_OFFICER"

    @property
    def can_review_protected_cases(self) -> bool:
        return self.is_resolving_officer or self.can_view_sensitive

    @property
    def is_read_only(self) -> bool:
        return self.role == "SUPER_ADMIN_READONLY"


def _legacy_allowed() -> bool:
    return os.getenv("NIVARAN_ALLOW_LEGACY_OFFICER_TOKEN") == "1" or bool(os.getenv("PYTEST_CURRENT_TEST"))


def _secret() -> bytes:
    raw = os.environ.get("OFFICER_JWT_SECRET")
    if not raw and _legacy_allowed():
        raw = os.environ.get("OFFICER_API_TOKEN")
    if not raw:
        raise HTTPException(status_code=503, detail="Officer auth is not configured")
    return raw.encode("utf-8")


def issue_token(principal: OfficerPrincipal, *, ttl_seconds: int = 8 * 3600) -> str:
    payload = {
        "uid": principal.user_id,
        "usr": principal.username,
        "role": principal.role,
        "dept": principal.department_id,
        "taluka": principal.taluka_scope,
        "sens": principal.can_view_sensitive,
        "level": principal.department_level,
        "exp": int(time.time()) + ttl_seconds,
    }
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    sig = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def parse_token(token: str) -> OfficerPrincipal:
    try:
        body, sig = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="invalid officer token") from exc
    expected = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise HTTPException(status_code=403, detail="invalid officer token")
    payload = json.loads(base64.urlsafe_b64decode(body.encode()))
    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=401, detail="officer token expired")
    return OfficerPrincipal(
        user_id=str(payload["uid"]),
        username=str(payload["usr"]),
        role=str(payload["role"]),
        department_id=payload.get("dept"),
        taluka_scope=payload.get("taluka"),
        can_view_sensitive=bool(payload.get("sens")),
        department_level=payload.get("level", "DUTY"),
    )


def authenticate(username: str, password: str) -> OfficerPrincipal:
    """Look up officer_accounts. Fail closed if DB is required and down."""
    dsn = os.environ.get("DATABASE_URL")
    persist = os.environ.get("NIVARAN_DB_PERSIST") == "1"
    if persist:
        if not dsn:
            raise HTTPException(status_code=503, detail="DATABASE_URL required for officer login")
        import psycopg

        try:
            kwargs = {"connect_timeout": 5}
            if os.environ.get("PGBOUNCER", "0") == "1":
                kwargs["prepare_threshold"] = None
            with psycopg.connect(dsn.replace("postgresql+psycopg://", "postgresql://"), **kwargs) as conn:
                row = conn.execute(
                    """
                    SELECT user_id, username, password_hash, role, department_id, taluka_scope,
                           can_view_sensitive, is_active, department_level
                    FROM officer_accounts WHERE username = %s
                    """,
                    (username,),
                ).fetchone()
        except Exception as exc:
            raise HTTPException(status_code=503, detail="officer directory unavailable") from exc
        if not row or not row[7] or not verify_password(password, row[2]):
            raise HTTPException(status_code=403, detail="invalid officer credentials")
        return OfficerPrincipal(
            user_id=str(row[0]),
            username=row[1],
            role=row[3],
            department_id=row[4],
            taluka_scope=row[5],
            can_view_sensitive=bool(row[6]),
            department_level=row[8] if len(row)>8 else "DUTY",
        )

    # Offline/dev fallback: shared token username is unused; password must match OFFICER_API_TOKEN.
    expected = os.environ.get("OFFICER_API_TOKEN")
    if not _legacy_allowed() or not expected or not hmac.compare_digest(password, expected):
        raise HTTPException(status_code=403, detail="invalid officer credentials")
    if username == "superadmin":
        return OfficerPrincipal("offline-super", username, "SUPER_ADMIN", None, None, False)
    if username == "resolver":
        return OfficerPrincipal("offline-resolver", username, "RESOLVING_OFFICER", None, None, False)
    dept = "D001"
    if username.startswith("officer.d") and len(username) >= 11:
        dept = username.split(".", 1)[1].upper()
    return OfficerPrincipal("offline-" + username, username, "OFFICER", dept, None, True)


def require_officer(authorization: str | None = Header(default=None)) -> OfficerPrincipal:
    token_env = os.environ.get("OFFICER_API_TOKEN")
    jwt_secret = os.environ.get("OFFICER_JWT_SECRET")
    if not token_env and not jwt_secret:
        raise HTTPException(
            status_code=503,
            detail="Officer RBAC not configured (set OFFICER_API_TOKEN or OFFICER_JWT_SECRET)",
        )
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="officer bearer token required")
    raw = authorization[7:].strip()
    # Backward-compatible shared token for existing tests.
    if token_env and raw == token_env:
        if not _legacy_allowed():
            raise HTTPException(status_code=403, detail="Shared officer token is disabled")
        return OfficerPrincipal("shared-officer", "shared-officer", "OFFICER", None, None, True)
    if token_env and "." not in raw:
        raise HTTPException(status_code=403, detail="invalid officer token")
    return parse_token(raw)


def require_officer_write(principal: OfficerPrincipal) -> OfficerPrincipal:
    if principal.is_read_only:
        raise HTTPException(status_code=405, detail="SUPER_ADMIN_READONLY cannot mutate")
    return principal


def require_super_admin_write(principal: OfficerPrincipal) -> OfficerPrincipal:
    if not principal.is_super_admin:
        raise HTTPException(status_code=403, detail="only the super admin can edit case information")
    return require_officer_write(principal)
