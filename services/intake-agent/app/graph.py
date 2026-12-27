"""Compiles the single-agent StateGraph.

parse_and_evaluate (LLM) -> policy_gate -> clarification_planner -> audit_builder.
Uses langgraph-checkpoint-postgres keyed by thread_id = draft_id when a DSN is
configured; otherwise an in-memory MemorySaver (unit tests / offline).
"""

from __future__ import annotations

import os

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from nodes import build_audit, parse_and_evaluate, plan_clarification, policy_gate
from state import IntakeState


def build_graph(catalog, llm, *, max_rounds: int = 3, model: str | None = None, checkpointer=None):
    g = StateGraph(IntakeState)
    g.add_node("parse_and_evaluate", lambda s: parse_and_evaluate(s, catalog, llm))
    g.add_node("policy_gate", lambda s: policy_gate(s, catalog))
    g.add_node("clarification_planner", lambda s: plan_clarification(s, max_rounds=max_rounds))
    g.add_node("audit_builder", lambda s: build_audit(s, model=model))

    g.set_entry_point("parse_and_evaluate")
    g.add_edge("parse_and_evaluate", "policy_gate")
    g.add_edge("policy_gate", "clarification_planner")
    g.add_edge("clarification_planner", "audit_builder")
    g.add_edge("audit_builder", END)

    return g.compile(checkpointer=checkpointer or MemorySaver())


def make_checkpointer():
    """Best-effort: Postgres checkpointer if LANGGRAPH_CHECKPOINT_DSN set, else memory.

    Any failure (lib missing, DB down) falls back to MemorySaver so Part 1 never
    hard-fails on checkpoint persistence.
    """
    dsn = os.environ.get("LANGGRAPH_CHECKPOINT_DSN") or os.environ.get("DATABASE_URL")
    if not dsn:
        return MemorySaver()
    dsn = dsn.replace("postgresql+psycopg://", "postgresql://")
    try:
        from langgraph.checkpoint.postgres import PostgresSaver

        cm = PostgresSaver.from_conn_string(dsn)
        saver = cm.__enter__()  # kept for process lifetime (long-lived service)
        saver.setup()
        return saver
    except Exception:
        return MemorySaver()


__all__ = ["build_graph", "make_checkpointer"]
