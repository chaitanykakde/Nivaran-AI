"""Hashed receipt_token verification for guest Confirm/Dispute.

Guests must present the one-time receipt token (verified against its SHA-256 hash
in ``receipt_tokens``). Logged-in users bypass this check (login hook).
"""

from __future__ import annotations

from fastapi import HTTPException

from domain.repository import Repository


def require_receipt_or_login(
    repo: Repository, grievance_id: str, token: str | None, *, is_authenticated: bool
) -> None:
    if is_authenticated:
        return  # logged-in bypass hook
    if not token or not repo.verify_receipt(grievance_id, token):
        raise HTTPException(status_code=403, detail="valid receipt_token required for guest feedback")


__all__ = ["require_receipt_or_login"]
