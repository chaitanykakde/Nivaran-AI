"""Process-wide singletons (in-memory for Part 1 local/offline).

A later pass swaps the in-memory repo/publisher for Postgres/SQS-backed ones
behind the same interfaces; routers depend only on these accessors.
"""

from __future__ import annotations

from config import settings
from domain.draft_service import DraftService
from domain.publisher import build_default_publisher
from domain.repository import InMemoryRepository, Repository
from guards.idempotency import IdempotencyGuard

_repo: Repository = InMemoryRepository()
_publisher = build_default_publisher()
_service = DraftService(_repo, _publisher, settings)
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
