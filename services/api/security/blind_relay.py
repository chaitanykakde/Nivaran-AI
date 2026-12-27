"""Blind relay token generator (ANON-xxx).

When a category is ``sensitive`` or ``identity_hiding`` (or the citizen requests
anonymity), the grievance is handled in MASKED_RELAY mode and the citizen is
represented only by an opaque ``ANON-xxx`` alias — never their real identity.
"""

from __future__ import annotations

from nivaran_contracts import generate_blind_relay_alias


def new_relay_alias() -> str:
    """Return a fresh ``ANON-xxx`` blind-relay alias."""
    return generate_blind_relay_alias()


__all__ = ["new_relay_alias"]
