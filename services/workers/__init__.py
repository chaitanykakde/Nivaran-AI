"""Nivaran AI — Component 4 (Part 2) SQS workers.

This package consumes the ``grievance.submitted`` SQS handoff (published by
``services/api`` after a ``#GRV`` row + ``AI_SYSTEM`` audit log commit) and runs
the Part 2 enrichment pipeline:

    policy_gate -> rag (precedents) -> clustering (#INC) -> sla -> audit -> outbox

Design invariants (see CLAUDE.md):
  * No LLM calls on passive/idle sweeps; embeddings are the ONLY place vectors
    are computed, and only during this backfill/enrichment step.
  * Deterministic + offline by default: ``EMBEDDING_PROVIDER=mock`` and
    ``WORKER_SQS_ENABLED=0`` need neither network, AWS, nor a database.
  * Every DB/AWS-touching path degrades gracefully (skips) when the resource is
    absent, so the unit suite runs with zero external dependencies.
  * ``is_real_contact == False`` departments NEVER receive a real external send
    (Safe Outbox sandboxes them); locked/sensitive categories are NEVER
    auto-closed (policy gate forces human review).
"""

from __future__ import annotations

__all__ = [
    "consumer",
    "embeddings",
    "rag",
    "clustering",
    "sla",
    "policy_gate",
    "outbox",
    "audit",
    "pipeline",
]
