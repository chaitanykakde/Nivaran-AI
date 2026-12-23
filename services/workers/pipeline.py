"""Part 2 enrichment pipeline for a single ``grievance.submitted`` event.

Order of stages (deterministic, dependency-injected):

    policy_gate -> rag (precedents) -> clustering (#INC) -> sla -> audit -> outbox

Everything is injectable (embedding provider, Safe Outbox, DB connection) so the
pipeline runs end-to-end in tests with mocks and no DB/AWS. When a live DB
connection is supplied, the DB-backed branches (embedding store/retrieve,
incident linking, SLA history, audit insert) run; when ``conn is None`` they skip
cleanly and the pipeline still returns a complete, PII-free result.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import audit as audit_mod
import policy_gate
import rag
import sla
from clustering import GrievanceCandidate, cluster_candidates, make_incident_id
from embeddings import EmbeddingProvider, get_embedding_provider
from outbox import Notification, SafeOutbox
from settings import WorkerSettings


@dataclass
class PipelineResult:
    """PII-free summary of what the pipeline decided for one grievance."""

    grievance_id: str
    policy: policy_gate.PolicyDecision
    precedents: list[str] = field(default_factory=list)
    incident_id: str | None = None
    clustered: bool = False
    sla: sla.SlaAssessment | None = None
    dispatch_sandboxed: bool | None = None
    audit_actions: list[str] = field(default_factory=list)

    def as_meta(self) -> dict:
        return {
            "grievance_id": self.grievance_id,
            "policy": self.policy.as_meta(),
            "precedents": self.precedents,
            "incident_id": self.incident_id,
            "clustered": self.clustered,
            "sla": self.sla.as_meta() if self.sla else None,
            "dispatch_sandboxed": self.dispatch_sandboxed,
            "audit_actions": self.audit_actions,
        }


# Category ids treated as critical infrastructure for SLA scoring. Kept as a
# small static set (water/power/health/road/public-safety families); the DB
# ``sensitive`` flag and locked ids are handled separately by the policy gate.
CRITICAL_INFRA_CATEGORY_IDS: frozenset[str] = frozenset(
    {"C001", "C002", "C003", "C010", "C017"}
)


class GrievancePipeline:
    """Deterministic, DI-friendly orchestrator."""

    def __init__(
        self,
        settings: WorkerSettings | None = None,
        embedding_provider: EmbeddingProvider | None = None,
        outbox: SafeOutbox | None = None,
    ) -> None:
        self.settings = settings or WorkerSettings.from_env()
        self.embeddings = embedding_provider or get_embedding_provider(
            self.settings.embedding_provider, dim=self.settings.embedding_dim
        )
        self.outbox = outbox or SafeOutbox()
        self._incident_seq = 0

    # --- DB helpers (all tolerate conn is None) ---------------------------

    def _department_is_real(self, conn, department_id: str) -> bool:
        if conn is None:
            return False  # offline: default to sandboxed (never send)
        row = conn.execute(
            "SELECT is_real_contact FROM department_directory WHERE department_id = %s",
            (department_id,),
        ).fetchone()
        return bool(row[0]) if row else False

    def _historical_resolution_days(self, conn, category_id: str) -> float | None:
        if conn is None:
            return None
        row = conn.execute(
            """
            SELECT AVG(resolution_date - submission_date)
            FROM grievance_history
            WHERE category_id = %s AND resolution_date IS NOT NULL
            """,
            (category_id,),
        ).fetchone()
        if row is None or row[0] is None:
            return None
        return float(row[0])

    def _category_sla_days(self, conn, category_id: str, policy: dict | None) -> int:
        if policy and policy.get("sla_days") is not None:
            return int(policy["sla_days"])
        return 7  # conservative default when the category row is unavailable

    def _link_incident(
        self, conn, event, vector: list[float]
    ) -> tuple[str | None, bool]:
        """Cluster the new grievance against recent active peers in its taluka.

        Returns ``(incident_id, clustered)``. Offline (conn is None) -> singleton
        incident id with ``clustered=False``.
        """
        taluka = event.payload.broad_location_taluka
        now = datetime.now(timezone.utc)
        self._incident_seq += 1
        fresh_incident = make_incident_id(self._incident_seq, year=now.year)

        if conn is None or taluka is None:
            return fresh_incident, False

        window_hours = self.settings.cluster_window_hours
        rows = conn.execute(
            """
            SELECT grievance_id, broad_location_taluka, submitted_at, status,
                   duplicate_cluster_id, embedding
            FROM grievances
            WHERE broad_location_taluka = %s
              AND status IN ('SUBMITTED', 'IN_REVIEW', 'DISPUTED')
              AND embedding IS NOT NULL
              AND submitted_at >= %s
            """,
            (taluka, now - _timedelta_hours(window_hours)),
        ).fetchall()

        candidates = [
            GrievanceCandidate(
                grievance_id=event.payload.grievance_id,
                taluka=taluka,
                submitted_at=now,
                vector=vector,
                status="SUBMITTED",
            )
        ]
        existing_cluster: dict[str, str | None] = {}
        for gid, tal, submitted, status, cluster_id, emb in rows:
            if gid == event.payload.grievance_id:
                continue
            candidates.append(
                GrievanceCandidate(
                    grievance_id=gid,
                    taluka=tal,
                    submitted_at=submitted,
                    vector=_parse_pgvector(emb),
                    status=status,
                )
            )
            existing_cluster[gid] = cluster_id

        assignment = cluster_candidates(
            candidates,
            similarity_threshold=self.settings.cluster_similarity_threshold,
            window_hours=window_hours,
            incident_start_seq=self._incident_seq,
            year=now.year,
        )
        incident = assignment[event.payload.grievance_id]

        # Reuse a peer's existing incident id if this grievance joined one.
        chosen = fresh_incident
        clustered = incident.is_shared
        if clustered:
            for member in incident.grievance_ids:
                prior = existing_cluster.get(member)
                if prior:
                    chosen = prior
                    break
            # Stamp the new grievance's cluster id.
            conn.execute(
                "UPDATE grievances SET duplicate_cluster_id = %s WHERE grievance_id = %s",
                (chosen, event.payload.grievance_id),
            )
        return chosen, clustered

    # --- main entrypoint --------------------------------------------------

    def process(self, event, conn=None) -> PipelineResult:
        """Run all stages for one event. ``conn`` may be ``None`` (offline)."""
        gid = event.payload.grievance_id
        audit_actions: list[str] = []

        # 1) Policy gate — authoritative re-check from the DB (fail-closed).
        policy_flags = policy_gate.load_category_policy(conn, str(event.payload.category_id))
        if policy_flags is None and conn is None:
            # Offline: trust the PII-free payload flags for the gate inputs.
            policy_flags = {
                "sensitive": event.payload.sensitive,
                "identity_hiding": event.payload.identity_hiding,
                "auto_resolution_allowed": str(event.payload.category_id)
                not in policy_gate.LOCKED_AUTO_CLOSE_IDS,
            }
        decision = policy_gate.evaluate_policy(str(event.payload.category_id), policy_flags)
        audit_mod.emit_audit(
            conn,
            audit_mod.build_audit(
                action="part2.policy_gate",
                grievance_id=gid,
                model_meta=decision.as_meta(),
            ),
        )
        audit_actions.append("part2.policy_gate")

        # 2) RAG — embed the grievance and pull top-k historical precedents.
        scrubbed = _scrubbed_text(event)
        vector, precedents = rag.backfill_and_retrieve(
            conn,
            self.embeddings,
            grievance_id=gid,
            scrubbed_summary=scrubbed,
            k=self.settings.rag_top_k,
        )
        precedent_ids = [p.grievance_id for p in precedents]
        audit_mod.emit_audit(
            conn,
            audit_mod.build_audit(
                action="part2.rag_precedents",
                grievance_id=gid,
                model_meta={
                    "provider": self.settings.embedding_provider,
                    "dim": len(vector),
                    "k": self.settings.rag_top_k,
                    "precedents": precedent_ids,
                },
            ),
        )
        audit_actions.append("part2.rag_precedents")

        # 3) Clustering — link into a root incident, preserving every #GRV id.
        incident_id, clustered = self._link_incident(conn, event, vector)

        # 4) SLA / priority scoring.
        sla_days = self._category_sla_days(conn, str(event.payload.category_id), policy_flags)
        hist_days = self._historical_resolution_days(conn, str(event.payload.category_id))
        assessment = sla.score_sla(
            sla_days=sla_days,
            historical_resolution_days=hist_days,
            critical_infrastructure=str(event.payload.category_id)
            in CRITICAL_INFRA_CATEGORY_IDS,
            base_priority=event.payload.priority,
        )
        audit_mod.emit_audit(
            conn,
            audit_mod.build_audit(
                action="part2.sla_scored",
                grievance_id=gid,
                model_meta={**assessment.as_meta(), "incident_id": incident_id, "clustered": clustered},
            ),
        )
        audit_actions.append("part2.sla_scored")

        # 5) Safe Outbox — sandboxed unless the department is a real contact.
        is_real = self._department_is_real(conn, str(event.payload.department_id))
        dispatch = self.outbox.dispatch(
            Notification(
                grievance_id=gid,
                department_id=str(event.payload.department_id),
                channel="webhook",
                subject=f"Grievance {gid} triaged",
                body="scrubbed summary omitted",  # never raw citizen text
            ),
            is_real_contact=is_real,
        )
        audit_mod.emit_audit(
            conn,
            audit_mod.build_audit(
                action="part2.outbox_dispatch",
                grievance_id=gid,
                model_meta=dispatch.as_meta(),
            ),
        )
        audit_actions.append("part2.outbox_dispatch")

        return PipelineResult(
            grievance_id=gid,
            policy=decision,
            precedents=precedent_ids,
            incident_id=incident_id,
            clustered=clustered,
            sla=assessment,
            dispatch_sandboxed=dispatch.sandboxed,
            audit_actions=audit_actions,
        )


# --- small helpers --------------------------------------------------------


def _scrubbed_text(event) -> str:
    """Build a PII-free text to embed from the already-scrubbed payload fields."""
    return " ".join(
        str(part)
        for part in (
            event.payload.category_id,
            event.payload.department_id,
            event.payload.broad_location_taluka or "",
            event.payload.priority,
        )
    ).strip()


def _timedelta_hours(hours: int):
    from datetime import timedelta

    return timedelta(hours=hours)


def _parse_pgvector(raw) -> list[float]:
    """Parse a pgvector value (list already, or ``[v1,v2,...]`` text) to floats."""
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return [float(x) for x in raw]
    text = str(raw).strip().lstrip("[").rstrip("]")
    if not text:
        return []
    return [float(x) for x in text.split(",")]


__all__ = ["PipelineResult", "GrievancePipeline", "CRITICAL_INFRA_CATEGORY_IDS"]
