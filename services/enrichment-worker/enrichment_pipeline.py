"""Component 2 pipeline: scrub, embed, RAG, #INC, atomic outbox."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
from time import monotonic
from dataclasses import dataclass
from functools import lru_cache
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

from incident_cluster import IncidentCandidate, decide_cluster, grouping_location, make_incident_code, update_centroid  # noqa: E402
from embeddings import get_embedding_provider  # noqa: E402
from nivaran_catalog.safety_tripwire import alleges_misconduct  # noqa: E402
from nivaran_catalog.category_canonicalize import canonical_category_id  # noqa: E402
from nivaran_catalog.pii_scrubber import embedding_text, scrub_text  # noqa: E402
from nivaran_catalog.provider import CatalogProvider, load_catalog_from_db  # noqa: E402
from nivaran_catalog.tracing import record_span  # noqa: E402
from nivaran_catalog.usage import record_usage_event, usage_context
from nivaran_db.locks import advisory_xact_lock  # noqa: E402
from routing_policy import evaluate  # noqa: E402
from tiered_rag import retrieve_tiered, to_pgvector_literal  # noqa: E402

logger = logging.getLogger("nivaran.enrichment")

EMBEDDING_VERSION = os.environ.get("EMBEDDING_VERSION", "gemini-embedding-001-v1")
UNMAPPED_TALUKA = "UNMAPPED"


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
        self._embed_cached = lru_cache(maxsize=256)(self._embed)

    def _embed(self, version: str, text: str) -> tuple[float, ...]:
        return tuple(self.embeddings.embed(text))

    def process_event(self, conn, event, *, message_id: str, worker_name: str = "enrichment-worker") -> EnrichmentResult:
        if conn is None:
            raise RuntimeError("database connection required; refusing to ACK")
        from nivaran_catalog import live_policy
        active_policy = live_policy.current(conn,lock=True)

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

        is_compound = bool(record.get("is_compound"))
        meta = record.get("ext_metadata") or {}
        if isinstance(meta, str):
            meta = json.loads(meta)
        llm_unavailable = (meta or {}).get("fallback_reason") == "LLM_UNAVAILABLE"
        secondary_ids = list(record.get("secondary_category_ids") or [])
        misconduct = bool((meta or {}).get("misconduct")) or alleges_misconduct(raw_text)
        taluka_name = record.get("broad_location_taluka")
        taluka_id = record.get("taluka_id") or catalog.taluka_id(taluka_name)
        unmapped = not taluka_id
        cluster_taluka = UNMAPPED_TALUKA if unmapped else taluka_id

        decision = evaluate(
            catalog,
            category_id=record["category_id"],
            department_id=record["responsible_department_id"],
            status=record["status"],
            is_compound=is_compound,
            unmapped_location=unmapped,
            llm_unavailable=llm_unavailable,
            secondary_category_ids=secondary_ids,
            misconduct=misconduct,
        )

        from services.tools.policy_runtime import overlay_routing
        decision = overlay_routing(conn,record,decision)
        scrubbed = scrub_text(raw_text)
        embed_input = embedding_text(scrubbed)
        digest = content_hash(embed_input)
        vector: list[float] = []
        context_health = "OK"
        skip_embed = (
            record.get("embedding") is not None
            and record.get("content_hash") == digest
            and record.get("embedding_version") == EMBEDDING_VERSION
        )
        with usage_context(grievance_id=gid, policy_version=(record.get("ext_metadata") or {}).get("policy_version")):
            started = monotonic()
            if skip_embed:
                record_usage_event("EMBEDDING", "gemini", getattr(self.embeddings, "model", ""),
                                   started, cache_hit=True)
                vector = _parse_vector(record.get("embedding"))
            else:
                try:
                    if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
                        # The LRU only calls the provider on cache misses.
                        previous = self._embed_cached.cache_info().hits
                        vector = list(self._embed_cached(EMBEDDING_VERSION, embed_input))
                        if self._embed_cached.cache_info().hits > previous:
                            record_usage_event("EMBEDDING", "gemini", getattr(self.embeddings, "model", ""),
                                               started, cache_hit=True)
                    else:
                        vector = self.embeddings.embed(embed_input)
                except Exception:
                    logger.exception("embedding failed grievance_id=%s", gid)
                    conn.execute(
                        "DELETE FROM processed_messages WHERE idempotency_key = %s",
                        (idem,),
                    )
                    raise

        metrics = None
        if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
            from incident_metrics import start_metrics

            metrics = start_metrics(decision.category_id, taluka_id, decision.department_id,
                                    to_pgvector_literal(vector) if vector else None, EMBEDDING_VERSION)
        rag = retrieve_tiered(
            conn,
            vector,
            category_id=decision.category_id,
            taluka_id=None if unmapped else taluka_id,
            department_id=decision.department_id,
            complaint_text=scrubbed,
            degraded=context_health == "DEGRADED_VECTOR" or not vector,
            exclude_grievance_id=gid,
        )
        if context_health == "OK":
            context_health = rag.context_health

        decision = evaluate(
            catalog,
            category_id=decision.category_id,
            department_id=decision.department_id,
            status=record["status"],
            context_health=context_health,
            is_compound=is_compound,
            unmapped_location=unmapped,
            llm_unavailable=llm_unavailable,
            secondary_category_ids=secondary_ids,
            misconduct=misconduct,
        )

        decision = overlay_routing(conn,{**record,"context_health":context_health},decision)
        occurred_at = record.get("submitted_at") or datetime.now(timezone.utc)
        sla_deadline = record.get("sla_due_at") or occurred_at + timedelta(days=decision.sla_days)
        if active_policy is not None:
            sla_deadline = live_policy.assess(active_policy,{**record,"context_health":context_health}).sla_due_at

        advisory_xact_lock(conn, cluster_taluka, decision.category_id)
        original_incident = record.get("incident_id")
        incident_code, link_type, incident_uuid, cluster_meta = self._match_or_create_incident(
            conn,
            grievance_id=gid,
            category_id=decision.category_id,
            department_id=decision.department_id,
            taluka_id=cluster_taluka,
            vector=vector,
            occurred_at=occurred_at,
            sla_deadline=sla_deadline,
            sensitive=decision.sensitive,
            identity_hiding=decision.identity_hiding,
            locality=grouping_location(record.get("nearby_landmark"), record.get("broad_location_locality"), record.get("address")),
            complaint_text=scrubbed,
            pin=(record["latitude"], record["longitude"]) if record.get("latitude") is not None
                and record.get("longitude") is not None else None,
            unmapped=unmapped,
            joint_work_order=bool(record.get("joint_work_order") or is_compound),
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
                best_active_cosine = %s,
                threshold_used = %s,
                cluster_decision = %s,
                candidate_incident_id = %s,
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
                None if unmapped else taluka_id,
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
                cluster_meta["best_active_cosine"],
                cluster_meta["threshold_used"],
                cluster_meta["cluster_decision"],
                cluster_meta["candidate_incident_id"],
                gid,
            ),
        )
        if original_incident and str(original_incident) != str(incident_uuid):
            conn.execute(
                """UPDATE incidents SET member_count=0 WHERE incident_id=%s AND provisional
                   AND NOT EXISTS (SELECT 1 FROM grievances WHERE incident_id=%s)""",
                (original_incident, original_incident),
            )
        if metrics:
            recurrence, workload = (future.result(timeout=2) for future in metrics)
            from services.tools.task_ownership import enabled as stronger_review
            if stronger_review():
                from incident_metrics import cited_recurrence
                recurrence=cited_recurrence(decision.category_id,taluka_id,to_pgvector_literal(vector) if vector else None,
                                            EMBEDDING_VERSION,record.get("broad_location_locality"))
            snapshot = {**recurrence, **workload, "sla_days": decision.sla_days}
            conn.execute(
                """UPDATE incidents SET recurrence_count=%s,is_chronic_hotspot=%s,
                   enrichment_snapshot=%s::jsonb,enriched_at=now() WHERE incident_id=%s""",
                (recurrence["recurrence_count"],recurrence["recurrence_count"]>=3,json.dumps(snapshot,default=str),incident_uuid),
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
                "taluka_id": None if unmapped else taluka_id,
                "is_sensitive": decision.sensitive,
                "identity_hiding": decision.identity_hiding,
                "auto_resolution_allowed": decision.auto_resolution_allowed,
                "is_compound": is_compound,
                "unmapped_location": unmapped,
            },
            "evidence": {
                "precedent_ids": rag.precedent_ids,
                "precedent_scores": rag.precedent_scores,
                "context_health": context_health,
                "best_active_cosine": cluster_meta["best_active_cosine"],
                "cluster_decision": cluster_meta["cluster_decision"],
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
            (
                gid,
                incident_uuid,
                decision.reason_code,
                json.dumps({
                    "model": EMBEDDING_VERSION if vector else None,
                    "context_health": context_health,
                    "link_type": link_type,
                    "cluster_decision": cluster_meta["cluster_decision"],
                    "best_active_cosine": cluster_meta["best_active_cosine"],
                }),
            ),
        )
        trace_url = record_span(
            str(record.get("draft_id") or gid),
            "enrichment.rag_and_cluster",
            input={"category_id": decision.category_id},
            as_type="retriever",
            output={
                "precedent_ids": rag.precedent_ids,
                "precedent_scores": rag.precedent_scores,
                "context_health": context_health,
                "incident_code": incident_code,
                "cluster_decision": cluster_meta["cluster_decision"],
                "best_active_cosine": cluster_meta["best_active_cosine"],
            },
            metadata={"embedding_version": EMBEDDING_VERSION, "policy_reasons": decision.reasons},
            sensitive=bool(decision.sensitive or decision.identity_hiding),
            grievance_id=gid,
        )
        if trace_url:
            conn.execute(
                "UPDATE grievances SET langfuse_trace_url = COALESCE(langfuse_trace_url, %s) WHERE grievance_id = %s",
                (trace_url, gid),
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
        locality: str | None = None,
        complaint_text: str | None = None,
        pin: tuple[float, float] | None = None,
        unmapped: bool = False,
        joint_work_order: bool = False,
    ) -> tuple[str, str, str, dict]:
        active_rows = [] if unmapped else conn.execute(
            """
            SELECT i.incident_id, i.incident_code, i.taluka_id, i.category_id,
                   CASE WHEN i.ai_taken_over_at IS NOT NULL OR EXISTS (
                       SELECT 1 FROM incident_work_orders w
                       WHERE w.incident_id=i.incident_id AND w.work_round=i.work_round
                   ) THEN 'WAITING_ON_DEPT' ELSE i.status END AS status,
                   i.centroid_embedding, i.created_at, i.resolved_at, i.is_private_isolated, i.member_count,
                   (
                     SELECT COALESCE(NULLIF(TRIM(g.nearby_landmark), ''), NULLIF(TRIM(g.broad_location_locality), ''), NULLIF(TRIM(g.address), ''))
                     FROM grievances g
                     WHERE g.incident_id = i.incident_id
                       AND COALESCE(NULLIF(TRIM(g.nearby_landmark), ''), NULLIF(TRIM(g.broad_location_locality), ''), NULLIF(TRIM(g.address), '')) IS NOT NULL
                     ORDER BY g.submitted_at ASC LIMIT 1
                   ) AS locality,
                   (
                     SELECT g.complaint_text FROM grievances g
                     WHERE g.incident_id = i.incident_id
                     ORDER BY g.submitted_at ASC LIMIT 1
                   ) AS complaint_text,
                   (SELECT g.address FROM grievances g WHERE g.incident_id=i.incident_id
                    ORDER BY g.submitted_at ASC LIMIT 1) AS grouping_address,
                   (SELECT ARRAY[g.latitude, g.longitude] FROM grievances g WHERE g.incident_id=i.incident_id
                    AND NOT g.is_historical AND g.latitude IS NOT NULL AND g.longitude IS NOT NULL
                    ORDER BY g.submitted_at ASC LIMIT 1) AS pin
            FROM incidents i
            WHERE i.taluka_id = %s AND i.category_id = %s
              AND NOT i.provisional
              AND i.status IN ('OPEN', 'IN_REVIEW', 'PARTIALLY_RESOLVED', 'REOPENED',
                               'WAITING_ON_DEPT', 'READY_FOR_CENTRAL_APPROVAL')
            """,
            (taluka_id, category_id),
        ).fetchall()
        resolved_rows = [] if unmapped else conn.execute(
            """
            SELECT i.incident_id, i.incident_code, i.taluka_id, i.category_id, i.status,
                   i.centroid_embedding, i.created_at, i.resolved_at, i.is_private_isolated, i.member_count,
                   (
                     SELECT COALESCE(NULLIF(TRIM(g.nearby_landmark), ''), NULLIF(TRIM(g.broad_location_locality), ''), NULLIF(TRIM(g.address), ''))
                     FROM grievances g
                     WHERE g.incident_id = i.incident_id
                       AND COALESCE(NULLIF(TRIM(g.nearby_landmark), ''), NULLIF(TRIM(g.broad_location_locality), ''), NULLIF(TRIM(g.address), '')) IS NOT NULL
                     ORDER BY g.submitted_at ASC LIMIT 1
                   ) AS locality, NULL AS complaint_text,
                   (SELECT g.address FROM grievances g WHERE g.incident_id=i.incident_id
                    ORDER BY g.submitted_at ASC LIMIT 1) AS grouping_address
            FROM incidents i
            WHERE i.taluka_id = %s AND i.category_id = %s AND NOT i.is_private_isolated
              AND status IN ('RESOLVED', 'CLOSED') AND resolved_at IS NOT NULL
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
                "locality": row[10] if len(row) > 10 else None,
                "complaint_text": row[11] if len(row) > 11 else None,
                "grouping_address": row[12] if len(row) > 12 else None,
                "pin": row[13] if len(row) > 13 else None,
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
                locality=grouping_location(data.get("locality"), None, data.get("grouping_address")),
                complaint_text=data.get("complaint_text"),
                pin=tuple(map(float, data["pin"])) if data.get("pin") else None,
            )

        decision = decide_cluster(
            taluka_id=None if unmapped else taluka_id,
            category_id=category_id,
            vector=vector,
            occurred_at=occurred_at,
            active=[_cand(r) for r in active_rows],
            recently_resolved=[_cand(r) for r in resolved_rows],
            sensitive=sensitive,
            identity_hiding=identity_hiding,
            locality=locality,
            pin=pin,
            allow_late_attach=not joint_work_order,
            complaint_text=complaint_text,
        )
        meta = {
            "best_active_cosine": decision.best_active_cosine,
            "threshold_used": decision.threshold_used,
            "cluster_decision": decision.reason_code,
            "candidate_incident_id": decision.candidate_incident_id,
        }
        if decision.action == "ATTACH_ACTIVE" and decision.incident_id:
            late = decision.reason_code == "ATTACHED_ACTIVE_WORK"
            row = conn.execute(
                """SELECT i.member_count, i.centroid_embedding FROM incidents i
                   WHERE i.incident_id=%s AND i.taluka_id=%s AND i.category_id=%s
                     AND NOT i.provisional AND NOT i.is_private_isolated
                     AND (
                       (%s AND i.status IN ('WAITING_ON_DEPT','PARTIALLY_RESOLVED','READY_FOR_CENTRAL_APPROVAL'))
                       OR (i.status IN ('OPEN','IN_REVIEW','PARTIALLY_RESOLVED','REOPENED')
                           AND i.ai_taken_over_at IS NULL AND NOT EXISTS (
                               SELECT 1 FROM incident_work_orders w
                               WHERE w.incident_id=i.incident_id AND w.work_round=i.work_round))
                     ) FOR UPDATE""",
                (decision.incident_id, taluka_id, category_id, late),
            ).fetchone()
            if row:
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
                if not late and os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
                    conn.execute(
                        "UPDATE incidents SET workflow_version=workflow_version+1 WHERE incident_id=%s",
                        (decision.incident_id,),
                    )
                return decision.incident_code or "", decision.reason_code, decision.incident_id, meta
            meta["cluster_decision"] = "CREATED_AFTER_CANDIDATE_CHANGED"

        seq_row = conn.execute("SELECT nextval('incident_code_seq') AS seq").fetchone()
        seq = seq_row["seq"] if isinstance(seq_row, dict) else seq_row[0]
        code = make_incident_code(int(seq), year=datetime.now(timezone.utc).year)
        private = sensitive or identity_hiding
        inserted = conn.execute(
            """
            INSERT INTO incidents (
                incident_code, status, category_id, department_id, taluka_id,
                is_private_isolated, joint_work_order, member_count, centroid_embedding, sla_deadline, prior_incident_id
            ) VALUES (%s, 'OPEN', %s, %s, %s, %s, %s, 1, %s::vector, %s, %s)
            RETURNING incident_id
            """,
            (
                code,
                category_id,
                department_id,
                taluka_id,
                private,
                joint_work_order,
                to_pgvector_literal(vector) if vector else None,
                sla_deadline,
                decision.incident_id if decision.action == "POST_CLOSURE_SPIKE" else None,
            ),
        ).fetchone()
        new_id = str(inserted[0] if not isinstance(inserted, dict) else inserted["incident_id"])
        link_type = meta["cluster_decision"]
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
        elif decision.reason_code == "CANDIDATE_RELATED" and decision.candidate_incident_id:
            conn.execute(
                """
                INSERT INTO incident_links (src_incident_id, dst_incident_id, link_type, confidence_score, reason_code)
                VALUES (%s, %s, 'CANDIDATE_RELATED', %s, 'CANDIDATE_RELATED')
                ON CONFLICT DO NOTHING
                """,
                (new_id, decision.candidate_incident_id, decision.score),
            )
            link_type = "CANDIDATE_RELATED"
        return code, link_type, new_id, meta


def _row_dict(conn, row) -> dict:
    cols = [d.name for d in conn.execute("SELECT * FROM grievances LIMIT 0").description]
    return dict(zip(cols, row))
