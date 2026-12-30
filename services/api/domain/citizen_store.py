"""Citizen account storage (offline in-memory default; Postgres when enabled).

Mirrors the project's repo pattern: an in-memory implementation keeps the API
fully runnable and testable without a database, and a Postgres-backed store takes
over when ``NIVARAN_DB_PERSIST=1`` (same env switch deps.py uses for the main
repository). Routers depend only on ``get_citizen_store()``.

Security invariants (see docs/CITIZEN_NOTIFICATION_AND_ACCESS.md):
  * ``password_hash`` is PBKDF2-SHA256 (packages/db/nivaran_db/passwords.py) —
    never plaintext/reversible.
  * reset / verify tokens are stored ONLY as SHA-256 hashes, with expiry and a
    single-use flag; the raw token is never persisted.
  * ``token_version`` is the stateless-session epoch: bumping it invalidates every
    outstanding citizen JWT (the JWT carries it as ``sv``).
"""

from __future__ import annotations

import os
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

import catalog_path  # noqa: F401
from nivaran_contracts import hash_token, verify_token


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class CitizenAccount:
    citizen_id: str
    email: str
    password_hash: str
    is_verified: bool = False
    token_version: int = 1
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)
    full_name: str | None = None
    mobile_number: str | None = None


@dataclass
class AuthTokenRecord:
    """Hashed, single-use reset / email-verification handle."""

    citizen_id: str
    purpose: str  # PASSWORD_RESET | EMAIL_VERIFY
    token_hash: str
    expires_at: datetime
    created_at: datetime = field(default_factory=_now)
    used_at: datetime | None = None


class CitizenStore:
    """Abstract-ish surface used by the citizen router and auth guard."""

    # -- accounts ----------------------------------------------------------
    def get_by_email(self, email: str) -> CitizenAccount | None:  # pragma: no cover
        raise NotImplementedError

    def get_by_id(self, citizen_id: str) -> CitizenAccount | None:  # pragma: no cover
        raise NotImplementedError

    def create(
        self, email: str, password_hash: str, *, full_name: str | None = None, mobile_number: str | None = None,
    ) -> CitizenAccount:  # pragma: no cover
        raise NotImplementedError

    def set_password(self, citizen_id: str, password_hash: str) -> None:  # pragma: no cover
        raise NotImplementedError

    def mark_verified(self, citizen_id: str) -> None:  # pragma: no cover
        raise NotImplementedError

    # -- single-use tokens -------------------------------------------------
    def add_token(self, citizen_id: str, purpose: str, raw_token: str, expires_at: datetime) -> None:  # pragma: no cover
        raise NotImplementedError

    def consume_token(self, purpose: str, raw_token: str) -> str | None:
        """Return the citizen_id if the raw token is valid+unused+unexpired, else None.

        On success the token is marked used (single-use) before returning.
        """
        raise NotImplementedError  # pragma: no cover

    def invalidate_tokens(self, citizen_id: str, purpose: str) -> None:  # pragma: no cover
        raise NotImplementedError


class InMemoryCitizenStore(CitizenStore):
    def __init__(self) -> None:
        self._by_id: dict[str, CitizenAccount] = {}
        self._by_email: dict[str, str] = {}  # email -> citizen_id
        self._tokens: list[AuthTokenRecord] = []
        self._lock = threading.RLock()

    def get_by_email(self, email: str) -> CitizenAccount | None:
        with self._lock:
            cid = self._by_email.get(email.strip().lower())
            return self._by_id.get(cid) if cid else None

    def get_by_id(self, citizen_id: str) -> CitizenAccount | None:
        with self._lock:
            return self._by_id.get(citizen_id)

    def create(
        self, email: str, password_hash: str, *, full_name: str | None = None, mobile_number: str | None = None,
    ) -> CitizenAccount:
        email = email.strip().lower()
        with self._lock:
            if email in self._by_email:
                raise ValueError("email already registered")
            account = CitizenAccount(
                citizen_id=str(uuid.uuid4()),
                email=email,
                password_hash=password_hash,
                full_name=full_name,
                mobile_number=mobile_number,
            )
            self._by_id[account.citizen_id] = account
            self._by_email[email] = account.citizen_id
            return account

    def set_password(self, citizen_id: str, password_hash: str) -> None:
        with self._lock:
            acc = self._by_id.get(citizen_id)
            if acc is None:
                return
            acc.password_hash = password_hash
            acc.token_version += 1  # invalidate every outstanding JWT
            acc.updated_at = _now()

    def mark_verified(self, citizen_id: str) -> None:
        with self._lock:
            acc = self._by_id.get(citizen_id)
            if acc is not None:
                acc.is_verified = True
                acc.updated_at = _now()

    def add_token(self, citizen_id: str, purpose: str, raw_token: str, expires_at: datetime) -> None:
        with self._lock:
            # A fresh token supersedes any outstanding one of the same purpose.
            self._tokens = [
                t for t in self._tokens
                if not (t.citizen_id == citizen_id and t.purpose == purpose and t.used_at is None)
            ]
            self._tokens.append(
                AuthTokenRecord(
                    citizen_id=citizen_id,
                    purpose=purpose,
                    token_hash=hash_token(raw_token),
                    expires_at=expires_at,
                )
            )

    def consume_token(self, purpose: str, raw_token: str) -> str | None:
        if not raw_token:
            return None
        now = _now()
        with self._lock:
            for rec in self._tokens:
                if rec.purpose != purpose or rec.used_at is not None:
                    continue
                if rec.expires_at < now:
                    continue
                if verify_token(raw_token, rec.token_hash):
                    rec.used_at = now
                    return rec.citizen_id
        return None

    def invalidate_tokens(self, citizen_id: str, purpose: str) -> None:
        now = _now()
        with self._lock:
            for rec in self._tokens:
                if rec.citizen_id == citizen_id and rec.purpose == purpose and rec.used_at is None:
                    rec.used_at = now


class PostgresCitizenStore(CitizenStore):
    """Postgres-backed store (used when NIVARAN_DB_PERSIST=1).

    Not exercised by the offline suite; the in-memory store backs tests/demo.
    """

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn.replace("postgresql+psycopg://", "postgresql://")

    def _connect(self):
        import psycopg
        from psycopg.rows import dict_row

        kwargs = {"row_factory": dict_row, "connect_timeout": 5}
        if os.environ.get("PGBOUNCER", "0") == "1":
            kwargs["prepare_threshold"] = None
        return psycopg.connect(self._dsn, **kwargs)

    @staticmethod
    def _row(r) -> CitizenAccount:
        return CitizenAccount(
            citizen_id=str(r["citizen_id"]),
            email=r["email"],
            password_hash=r["password_hash"],
            is_verified=bool(r["is_verified"]),
            token_version=int(r["token_version"]),
            created_at=r["created_at"],
            updated_at=r["updated_at"],
            full_name=r["full_name"],
            mobile_number=r["mobile_number"],
        )

    def get_by_email(self, email: str) -> CitizenAccount | None:
        with self._connect() as c:
            r = c.execute("SELECT * FROM citizens WHERE email=%s", (email.strip().lower(),)).fetchone()
        return self._row(r) if r else None

    def get_by_id(self, citizen_id: str) -> CitizenAccount | None:
        with self._connect() as c:
            r = c.execute("SELECT * FROM citizens WHERE citizen_id=%s", (citizen_id,)).fetchone()
        return self._row(r) if r else None

    def create(
        self, email: str, password_hash: str, *, full_name: str | None = None, mobile_number: str | None = None,
    ) -> CitizenAccount:
        email = email.strip().lower()
        from psycopg.errors import UniqueViolation

        try:
            with self._connect() as c:
                r = c.execute(
                    """INSERT INTO citizens (email, password_hash, full_name, mobile_number)
                       VALUES (%s,%s,%s,%s) RETURNING *""",
                    (email, password_hash, full_name, mobile_number),
                ).fetchone()
        except UniqueViolation as exc:
            raise ValueError("email already registered") from exc
        return self._row(r)

    def set_password(self, citizen_id: str, password_hash: str) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE citizens SET password_hash=%s, token_version=token_version+1, updated_at=now() "
                "WHERE citizen_id=%s",
                (password_hash, citizen_id),
            )
            c.commit()

    def mark_verified(self, citizen_id: str) -> None:
        with self._connect() as c:
            c.execute("UPDATE citizens SET is_verified=true, updated_at=now() WHERE citizen_id=%s", (citizen_id,))
            # Release queued status updates immediately once address ownership is proven.
            c.execute(
                """UPDATE outbox_events SET next_attempt_at=NOW()
                   WHERE event_type='CITIZEN_EMAIL' AND status='PENDING'
                     AND aggregate_id IN (SELECT grievance_id FROM grievances WHERE citizen_id=%s)""",
                (citizen_id,),
            )
            c.commit()

    def add_token(self, citizen_id: str, purpose: str, raw_token: str, expires_at: datetime) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE citizen_auth_tokens SET used_at=now() "
                "WHERE citizen_id=%s AND purpose=%s AND used_at IS NULL",
                (citizen_id, purpose),
            )
            c.execute(
                "INSERT INTO citizen_auth_tokens (citizen_id, purpose, token_hash, expires_at) "
                "VALUES (%s,%s,%s,%s)",
                (citizen_id, purpose, hash_token(raw_token), expires_at),
            )
            c.commit()

    def consume_token(self, purpose: str, raw_token: str) -> str | None:
        if not raw_token:
            return None
        th = hash_token(raw_token)
        with self._connect() as c:
            r = c.execute(
                "UPDATE citizen_auth_tokens SET used_at=now() "
                "WHERE purpose=%s AND token_hash=%s AND used_at IS NULL AND expires_at > now() "
                "RETURNING citizen_id",
                (purpose, th),
            ).fetchone()
            c.commit()
        return str(r["citizen_id"]) if r else None

    def invalidate_tokens(self, citizen_id: str, purpose: str) -> None:
        with self._connect() as c:
            c.execute(
                "UPDATE citizen_auth_tokens SET used_at=now() "
                "WHERE citizen_id=%s AND purpose=%s AND used_at IS NULL",
                (citizen_id, purpose),
            )
            c.commit()


_store: CitizenStore | None = None
_store_lock = threading.Lock()


def get_citizen_store() -> CitizenStore:
    """Process-wide citizen store singleton (in-memory unless NIVARAN_DB_PERSIST=1)."""
    global _store
    if _store is None:
        with _store_lock:
            if _store is None:
                if os.environ.get("NIVARAN_DB_PERSIST") == "1":
                    dsn = os.environ.get("DATABASE_URL")
                    if not dsn:
                        raise RuntimeError("NIVARAN_DB_PERSIST=1 requires DATABASE_URL")
                    _store = PostgresCitizenStore(dsn)
                else:
                    _store = InMemoryCitizenStore()
    return _store


def reset_citizen_store_for_tests() -> None:
    """Drop the singleton so a test can start from a clean store."""
    global _store
    with _store_lock:
        _store = None


__all__ = [
    "CitizenAccount",
    "AuthTokenRecord",
    "CitizenStore",
    "InMemoryCitizenStore",
    "PostgresCitizenStore",
    "get_citizen_store",
    "reset_citizen_store_for_tests",
]
