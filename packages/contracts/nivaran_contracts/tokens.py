"""SHA-256 token utilities.

Part 1 rule: ``stream_token`` and ``receipt_token`` are issued once to the client
and stored ONLY as SHA-256 hex digests (``CHAR(64)``). Raw tokens are never
persisted. Verification is constant-time to avoid timing oracles.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

#: Advertised in .env as TOKEN_HASH_ALG; kept here as the single source of truth.
TOKEN_HASH_ALG = "sha256"

#: Length of a SHA-256 hex digest. Matches the CHAR(64) columns in the schema.
TOKEN_HASH_LEN = 64


def generate_token(nbytes: int = 32) -> str:
    """Return a new high-entropy, URL-safe raw token (issued once to a client)."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest to store in the database (64 chars)."""
    if not isinstance(raw_token, str) or raw_token == "":
        raise ValueError("raw_token must be a non-empty string")
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_token(raw_token: str, stored_hash: str) -> bool:
    """Constant-time check that ``raw_token`` hashes to ``stored_hash``.

    Returns False (never raises) on malformed input so guards can treat any
    failure uniformly as "unauthorized".
    """
    if not raw_token or not stored_hash:
        return False
    try:
        candidate = hash_token(raw_token)
    except ValueError:
        return False
    return hmac.compare_digest(candidate, stored_hash)


def generate_blind_relay_alias() -> str:
    """Return an ``ANON-xxx`` blind-relay alias for masked/sensitive grievances.

    Used when a category is ``sensitive`` or ``identity_hiding`` so the citizen's
    identity is never exposed to downstream officers.
    """
    return "ANON-" + secrets.token_hex(3).upper()  # e.g. ANON-74B2F1


__all__ = [
    "TOKEN_HASH_ALG",
    "TOKEN_HASH_LEN",
    "generate_token",
    "hash_token",
    "verify_token",
    "generate_blind_relay_alias",
]
