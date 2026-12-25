"""Component 2 pipeline: scrub, embed, RAG, #INC, atomic outbox."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
for extra in (
        _ROOT / "services" / "workers",
        _ROOT / "packages" / "db",
        _ROOT / "packages" / "catalog",
        _HERE,
):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from incident_cluster import IncidentCandidate, decide_cluster, make_incident_code, update_centroid  # noqa: E402
from embeddings import get_embedding_provider  # noqa: E402
from nivaran_catalog.category_canonicalize import canonical_category_id  # noqa: E402
from nivaran_catalog.pii_scrubber import scrub_text  # noqa: E402
from nivaran_catalog.provider import CatalogProvider, load_catalog_from_db  # noqa: E402
from nivaran_db.locks import advisory_xact_lock  # noqa: E402
from routing_policy import evaluate  # noqa: E402
from tiered_rag import retrieve_tiered, to_pgvector_literal  # noqa: E402

logger = logging.getLogger("nivaran.enrichment")

EMBEDDING_VERSION = os.environ.get("EMBEDDING_VERSION", "gemini-embedding-001-v1")


@dataclass
class EnrichmentResult:
    grievance_id: str
    incident_code: str | None
    context_health: str
    routing_lane: str
    reason_code: str
    duplicate: bool = False


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _parse_vector(raw) -> list[float]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple)):
        return [float(x) for x in raw]
    text = str(raw).strip().lstrip("[").rstrip("]")
    return [float(x) for x in text.split(",")] if text else []


class EnrichmentPipeline:
    def __init__(self, *, embedding_provider=None, catalog: CatalogProvider | None = None) -> None:
        self.embeddings = embedding_provider or get_embedding_provider()
        self.catalog = catalog

    def process_event(self, conn, event, *, message_id: str, worker_name: str = "enrichment-worker") -> EnrichmentResult:
        if conn is None:
            raise RuntimeError("database connection required; refusing to ACK")

        gid = event.payload.grievance_id
        idem = f"enrich:{gid}:{event.event_id}"
        inserted = conn.execute(
            """
            INSERT INTO processed_messages (message_id, idempotency_key, worker_name)
            VALUES (%s, %s, %s)
            ON CONFLICT DO NOTHING
            RETURNING message_id
            """,
            (message_id or event.event_id, idem, worker_name),
        ).fetchone()
        if inserted is None:
            return EnrichmentResult(gid, None, "OK", "HUMAN_QUEUE", "DUPLICATE", duplicate=True)

        row = conn.execute("SELECT * FROM grievances WHERE grievance_id = %s", (gid,)).fetchone()
        if row is None:
            raise RuntimeError(f"grievance {gid} missing; refusing to ACK")
        record = row if isinstance(row, dict) else _row_dict(conn, row)

        catalog = self.catalog or CatalogProvider(db_loader=lambda: load_catalog_from_db(conn), ttl_seconds=15)
        raw_text = record.get("complaint_text") or record.get("scrubbed_summary") or ""
        canonical_id = canonical_category_id(raw_text, record["category_id"]) or record["category_id"]
        if canonical_id != record["category_id"]:
            conn.execute(
                "UPDATE grievances SET category_id = %s, updated_at = NOW() WHERE grievance_id = %s",
                (canonical_id, gid),
            )
            record["category_id"] = canonical_id
        decision = evaluate(
            catalog,
            category_id=record["category_id"],
            department_id=record["responsible_department_id"],
            status=record["status"],
        )
        taluka_name = record.get("broad_location_taluka")
        taluka_id = record.get("taluka_id") or catalog.taluka_id(taluka_name)
        if not taluka_id:
            decision = evaluate(
                catalog,
                category_id=record["category_id"],
                department_id="D020",
                status=record["status"],
                context_health="DEGRADED_POLICY",
            )
            taluka_id = "T015"

        scrubbed = scrub_text(raw_text)
        digest = content_hash(scrubbed)
        vector: list[float] = []
        context_health = "OK"
        skip_embed = (
            record.get("embedding") is not None
            and record.get("content_hash") == digest
            and record.get("embedding_version") == EMBEDDING_VERSION
        )
        if skip_embed:
            vector = _parse_vector(record.get("embedding"))
        else:
            try:
                vector = self.embeddings.embed(scrubbed)
            except Exception:
                logger.exception("embedding failed grievance_id=%s", gid)
                # Leave the SQS message unacked so burst 429s retry instead of
                # permanently marking DEGRADED_VECTOR. Drop the idempotency claim
                # so the redelivery is not treated as a duplicate no-op.
                conn.execute(
                    "DELETE FROM processed_messages WHERE idempotency_key = %s",
                    (idem,),
                )
                raise

        rag = retrieve_tiered(
            conn,
            vector,
            category_id=decision.category_id,
            taluka_id=taluka_id,
            department_id=decision.department_id,
            complaint_text=scrubbed,
            degraded=context_health == "DEGRADED_VECTOR" or not vector,
        )
        if context_health == "OK":
            context_health = rag.context_health

        decision = evaluate(
            catalog,
            category_id=decision.category_id,
            department_id=decision.department_id,
            status=record["status"],
            context_health=context_health,
        )

        sla_deadline = datetime.now(timezone.utc) + timedelta(days=decision.sla_days)
        occurred_at = record.get("submitted_at") or datetime.now(timezone.utc)

        # External embed/RAG done. Advisory lock only around #INC match/insert.
        advisory_xact_lock(conn, taluka_id, decision.category_id)
        incident_code, link_type, incident_uuid = self._match_or_create_incident(
            conn,
            grievance_id=gid,
            category_id=decision.category_id,
            department_id=decision.department_id,
            taluka_id=taluka_id,
            vector=vector,
            occurred_at=occurred_at,
            sla_deadline=sla_deadline,
            sensitive=decision.sensitive,
            identity_hiding=decision.identity_hiding,
        )

        relay = record.get("anon_relay_token")
        if decision.identity_hiding or decision.sensitive:
            relay = relay or f"ANON-{gid[-6:]}"

        conn.execute(
            """
            UPDATE grievances SET
                complaint_text = %s,
                embedding = CASE WHEN %s THEN %s::vector ELSE embedding END,
                embedding_model = %s,
                embedding_version = %s,
                content_hash = %s,
                taluka_id = %s,
                incident_id = %s,
                duplicate_cluster_id = %s,
                precedent_ids = %s,
                precedent_scores = %s::jsonb,
                context_health = %s,
                sla_due_at = COALESCE(sla_due_at, %s),
                sensitive = %s,
                identity_hiding = %s,
                anon_relay_token = COALESCE(anon_relay_token, %s),
                responsible_department_id = %s,
                updated_at = NOW()
            WHERE grievance_id = %s
            """,
            (
                scrubbed,
                bool(vector),
                to_pgvector_literal(vector) if vector else None,
                getattr(self.embeddings, "model", None) or "mock-hashing",
                EMBEDDING_VERSION,
                digest,
                taluka_id,
                incident_uuid,
                incident_code,
                rag.precedent_ids,
                json.dumps(rag.precedent_scores),
                context_health,
                sla_deadline,
                decision.sensitive,
                decision.identity_hiding,
                relay,
                decision.department_id,
                gid,
            ),
        )
        payload = {
            "schema_version": "1.0",
            "idempotency_key": f"route:{gid}:v1",
            "grievance_id": gid,
            "incident_code": incident_code,
            "link_type": link_type,
            "policy_lock": {
                "category_id": decision.category_id,
                "department_id": decision.department_id,
                "taluka_id": taluka_id,
                "is_sensitive": decision.sensitive,
                "identity_hiding": decision.identity_hiding,
                "auto_resolution_allowed": decision.auto_resolution_allowed,
            },
            "evidence": {
                "precedent_ids": rag.precedent_ids,
                "precedent_scores": rag.precedent_scores,
                "context_health": context_health,
            },
            "routing": {"lane": decision.lane, "reason_code": decision.reason_code},
        }
        conn.execute(
            """
            INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
            VALUES (%s, 'ROUTE_READY', 'GRIEVANCE', %s, %s::jsonb)
            ON CONFLICT (idempotency_key) DO NOTHING
            """,
            (f"route:{gid}:v1", gid, json.dumps(payload)),
        )
        conn.execute(
            """
            INSERT INTO audit_logs (
                actor, actor_type, actor_id, action, grievance_id, incident_id, reason_code, metadata
            ) VALUES (
                'AI_SYSTEM', 'AI_SYSTEM', 'comp2-worker', 'comp2.enriched', %s, %s, %s, %s::jsonb
            )
            """,
            (gid, incident_uuid, decision.reason_code, json.dumps({"context_health": context_health, "link_type": link_type})),
        )
        return EnrichmentResult(gid, incident_code, context_health, decision.lane, decision.reason_code)

    def _match_or_create_incident(
        self,
        conn,
        *,
        grievance_id: str,
        category_id: str,
        department_id: str,
        taluka_id: str,
        vector: list[float],
        occurred_at,
        sla_deadline,
        sensitive: bool,
        identity_hiding: bool,
    ) -> tuple[str, str, str]:
        active_rows = conn.execute(
            """
            SELECT incident_id, incident_code, taluka_id, category_id, status,
                   centroid_embedding, created_at, resolved_at, is_private_isolated, member_count
            FROM incidents
            WHERE taluka_id = %s AND category_id = %s
              AND status IN ('OPEN', 'IN_REVIEW', 'PARTIALLY_RESOLVED', 'REOPENED')
            """,
            (taluka_id, category_id),
        ).fetchall()
        resolved_rows = conn.execute(
            """
            SELECT incident_id, incident_code, taluka_id, category_id, status,
                   centroid_embedding, created_at, resolved_at, is_private_isolated, member_count
            FROM incidents
            WHERE taluka_id = %s AND category_id = %s
              AND status = 'RESOLVED' AND resolved_at IS NOT NULL
            ORDER BY resolved_at DESC
            LIMIT 20
            """,
            (taluka_id, category_id),
        ).fetchall()

        def _cand(row) -> IncidentCandidate:
            data = row if isinstance(row, dict) else {
                "incident_id": row[0], "incident_code": row[1], "taluka_id": row[2],
                "category_id": row[3], "status": row[4], "centroid_embedding": row[5],
                "created_at": row[6], "resolved_at": row[7], "is_private_isolated": row[8],
                "member_count": row[9],
            }
            return IncidentCandidate(
                incident_id=str(data["incident_id"]),
                incident_code=data["incident_code"],
                taluka_id=data["taluka_id"],
                category_id=data["category_id"],
                status=data["status"],
                centroid=_parse_vector(data["centroid_embedding"]),
                created_at=data["created_at"],
                resolved_at=data["resolved_at"],
                is_private_isolated=bool(data["is_private_isolated"]),
            )

        decision = decide_cluster(
            taluka_id=taluka_id,
            category_id=category_id,
            vector=vector,
            occurred_at=occurred_at,
            active=[_cand(r) for r in active_rows],
            recently_resolved=[_cand(r) for r in resolved_rows],
            sensitive=sensitive,
            identity_hiding=identity_hiding,
        )
        if decision.action == "ATTACH_ACTIVE" and decision.incident_id:
            row = conn.execute(
                "SELECT member_count, centroid_embedding FROM incidents WHERE incident_id = %s FOR UPDATE",
                (decision.incident_id,),
            ).fetchone()
            count = row[0] if not isinstance(row, dict) else row["member_count"]
            centroid = _parse_vector(row[1] if not isinstance(row, dict) else row["centroid_embedding"])
            new_centroid = update_centroid(centroid, vector, count) if vector else centroid
            conn.execute(
                """
                UPDATE incidents
                SET member_count = member_count + 1,
                    centroid_embedding = CASE WHEN %s THEN %s::vector ELSE centroid_embedding END,
                    updated_at = NOW()
                WHERE incident_id = %s
                """,
                (bool(new_centroid), to_pgvector_literal(new_centroid) if new_centroid else None, decision.incident_id),
            )
            return decision.incident_code or "", "ATTACHED_ACTIVE", decision.incident_id

        seq_row = conn.execute("SELECT nextval('incident_code_seq') AS seq").fetchone()
        seq = seq_row["seq"] if isinstance(seq_row, dict) else seq_row[0]
        code = make_incident_code(int(seq), year=datetime.now(timezone.utc).year)
        private = sensitive or identity_hiding
        inserted = conn.execute(
            """
            INSERT INTO incidents (
                incident_code, status, category_id, department_id, taluka_id,
                is_private_isolated, member_count, centroid_embedding, sla_deadline, prior_incident_id
            ) VALUES (%s, 'OPEN', %s, %s, %s, %s, 1, %s::vector, %s, %s)
            RETURNING incident_id
            """,
            (
                code,
                category_id,
                department_id,
                taluka_id,
                private,
                to_pgvector_literal(vector) if vector else None,
                sla_deadline,
                decision.incident_id if decision.action == "POST_CLOSURE_SPIKE" else None,
            ),
        ).fetchone()
        new_id = str(inserted[0] if not isinstance(inserted, dict) else inserted["incident_id"])
        link_type = "CREATED_NEW"
        if decision.action == "POST_CLOSURE_SPIKE" and decision.incident_id:
            conn.execute(
                """
                INSERT INTO incident_links (src_incident_id, dst_incident_id, link_type, confidence_score, reason_code)
                VALUES (%s, %s, 'POST_CLOSURE_SPIKE', %s, 'POST_CLOSURE_SPIKE')
                ON CONFLICT DO NOTHING
                """,
                (new_id, decision.incident_id, decision.score),
            )
            link_type = "POST_CLOSURE_SPIKE"
        return code, link_type, new_id


def _row_dict(conn, row) -> dict:
    cols = [d.name for d in conn.execute("SELECT * FROM grievances LIMIT 0").description]
    return dict(zip(cols, row))
