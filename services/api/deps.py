"""Process-wide singletons (in-memory for Part 1 local/offline).

A later pass swaps the in-memory repo/publisher for Postgres/SQS-backed ones
behind the same interfaces; routers depend only on these accessors.
"""

from __future__ import annotations

import os

from config import settings
from domain.draft_service import DraftService
from domain.publisher import build_default_publisher
from domain.repository import InMemoryRepository, Repository
from guards.idempotency import IdempotencyGuard

_repo: Repository = InMemoryRepository()
_publisher = build_default_publisher()

# Opt-in: route classification through the LangGraph intake agent (real LLM +
# live catalog) when NIVARAN_USE_AGENT=1. Default off keeps the API offline-safe.
_classifier = None
if os.environ.get("NIVARAN_USE_AGENT") == "1":
    try:
        from domain.agent_bridge import build_agent_classifier

        _classifier = build_agent_classifier()
    except Exception as exc:  # pragma: no cover - degrade gracefully to keywords
        import sys

        print(f"[deps] intake agent disabled ({exc}); using keyword classifier", file=sys.stderr)
        _classifier = None

_service = DraftService(_repo, _publisher, settings, classifier=_classifier)
_idempotency = IdempotencyGuard()


def get_repo() -> Repository:
    return _repo


def get_service() -> DraftService:
    return _service


def get_publisher():
    return _publisher


def get_idempotency() -> IdempotencyGuard:
    return _idempotency


__all__ = ["get_repo", "get_service", "get_publisher", "get_idempotency"]
