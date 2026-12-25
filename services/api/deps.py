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

_ALLOW_INMEMORY = os.environ.get("NIVARAN_ALLOW_INMEMORY", "1") == "1"
if os.environ.get("NIVARAN_DB_PERSIST") == "1":
    if not os.environ.get("DATABASE_URL"):
        raise RuntimeError("NIVARAN_DB_PERSIST=1 requires DATABASE_URL (fail closed)")
    from domain.pg_repository import PostgresRepository

    _repo: Repository = PostgresRepository(os.environ["DATABASE_URL"])
elif _ALLOW_INMEMORY:
    # QUARANTINE: in-memory repo is for offline tests/demo only.
    _repo = InMemoryRepository()
else:
    raise RuntimeError("in-memory repository disabled; set NIVARAN_DB_PERSIST=1")
_publisher = build_default_publisher()

# Opt-in: route classification through the LangGraph intake agent (real LLM +
# live catalog) when NIVARAN_USE_AGENT=1. Default off keeps the API offline-safe.
_classifier = None
_taluka_resolver = None
_intake_service = None
_goal_agent = None
if os.environ.get("NIVARAN_USE_AGENT") == "1":
    try:
        from domain.agent_bridge import (
            build_agent_classifier,
            build_intake_service,
            build_taluka_resolver,
        )
        from domain.goal_agent import GoalIntakeAgent
        from domain.goal_llm import build_goal_llm
        from domain.intake_tools import IntakeToolbox

        _classifier = build_agent_classifier()
        _taluka_resolver = build_taluka_resolver()
        _intake_service = build_intake_service()
        _goal_agent = GoalIntakeAgent(_repo, llm=build_goal_llm(), toolbox=IntakeToolbox(_repo))
    except Exception as exc:  # pragma: no cover - degrade gracefully to keywords
        import sys

        print(f"[deps] intake agent disabled ({exc}); using keyword classifier", file=sys.stderr)
        _classifier = None
        _taluka_resolver = None
        _intake_service = None
        _goal_agent = None

_service = DraftService(
    _repo,
    _publisher,
    settings,
    classifier=_classifier,
    taluka_resolver=_taluka_resolver,
    intake_agent=_goal_agent,
)
_idempotency = IdempotencyGuard()


def get_intake_service():
    """The LangGraph IntakeService when NIVARAN_USE_AGENT=1, else None (endpoint falls back)."""
    return _intake_service


def get_repo() -> Repository:
    return _repo


def get_service() -> DraftService:
    return _service


def get_publisher():
    return _publisher


def get_idempotency() -> IdempotencyGuard:
    return _idempotency


__all__ = ["get_repo", "get_service", "get_publisher", "get_idempotency"]
