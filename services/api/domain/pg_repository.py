"""PostgreSQL-backed repository (persists drafts, #GRV, receipts, AI_SYSTEM audit).

Implements the same Repository interface as InMemoryRepository, writing to the
intake_drafts / grievances / receipt_tokens / audit_logs tables. Enabled via
NIVARAN_DB_PERSIST=1 (+ DATABASE_URL); default stays in-memory so offline tests
are unaffected. Opens a short-lived autocommit connection per call (fine for the
Part 1 submission path and cloud verification).
"""

from __future__ import annotations

from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Json

from nivaran_contracts import (
    DraftStatus,
    GrievanceStatus,
    PrivacyMode,
    Urgency,
    hash_token,
    verify_token,
)

from .records import AuditRecord, DraftRecord, GrievanceRecord, ReceiptRecord
from .repository import Repository


def _s(v):
    return v.value if hasattr(v, "value") else v


class PostgresRepository(Repository):
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn.replace("postgresql+psycopg://", "postgresql://")

    def _conn(self):
        kwargs = {"autocommit": True, "row_factory": dict_row, "connect_timeout": 15}
        if __import__("os").environ.get("PGBOUNCER", "0") == "1":
            kwargs["prepare_threshold"] = None
        return psycopg.connect(self._dsn, **kwargs)

    def create_draft(self, draft: DraftRecord) -> DraftRecord:
        with self._conn() as c:
            c.execute(
                """INSERT INTO intake_drafts
                   (draft_id, channel, idempotency_key, status, stream_token_hash, loop_round,
                    category_id, responsible_department_id, broad_location_taluka, broad_location_locality,
                    urgency, privacy_mode, anon_relay_token, scrubbed_summary, scrubbed_text,
                    pending_questions, missing_fields, created_at, updated_at, expires_at,
                    language_code, detected_language, intake_confidence, location_confidence,
                    needs_location_triage, clarification_attempts, intent, is_compound,
                    secondary_category_ids, joint_work_order, ext_metadata)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                           %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (draft.draft_id, draft.channel, draft.idempotency_key, _s(draft.status),
                 draft.stream_token_hash, draft.loop_round, draft.category_id,
                 draft.responsible_department_id, draft.broad_location_taluka, draft.broad_location_locality,
                 _s(draft.urgency), _s(draft.privacy_mode), draft.anon_relay_token, draft.scrubbed_summary,
                 draft.scrubbed_text, Json(draft.pending_questions), Json(draft.missing_fields),
                 draft.created_at, draft.updated_at, draft.expires_at,
                 draft.language_code, draft.detected_language, draft.intake_confidence,
                 draft.location_confidence, draft.needs_location_triage, Json(draft.clarification_attempts),
                 draft.intent, draft.is_compound, draft.secondary_category_ids, draft.joint_work_order,
                 Json({
                     **(draft.ext_metadata or {}),
                     "taluka_prompted": draft.taluka_prompted,
                     "clarification_attempts": draft.clarification_attempts,
                     "detected_language": draft.detected_language,
                     "taluka_id": draft.taluka_id,
                     "fallback_reason": draft.fallback_reason,
                     "sensitive": draft.sensitive,
                     "identity_hiding": draft.identity_hiding,
                 })),
            )
        return draft

    def _row_to_draft(self, r: dict) -> DraftRecord:
        meta = r.get("ext_metadata") or {}
        return DraftRecord(
            draft_id=str(r["draft_id"]), channel=r["channel"], idempotency_key=r["idempotency_key"],
            status=DraftStatus(r["status"]), stream_token_hash=r["stream_token_hash"],
            loop_round=r["loop_round"], category_id=r["category_id"],
            responsible_department_id=r["responsible_department_id"],
            broad_location_taluka=r["broad_location_taluka"], broad_location_locality=r["broad_location_locality"],
            urgency=Urgency(r["urgency"]), privacy_mode=PrivacyMode(r["privacy_mode"]),
            anon_relay_token=r["anon_relay_token"], scrubbed_summary=r["scrubbed_summary"],
            scrubbed_text=r["scrubbed_text"], pending_questions=r["pending_questions"] or [],
            missing_fields=r["missing_fields"] or [], created_at=r["created_at"],
            updated_at=r["updated_at"], expires_at=r["expires_at"],
            language_code=r.get("language_code") or "en",
            detected_language=r.get("detected_language") or r.get("language_code") or "en",
            intake_confidence=r.get("intake_confidence") or "MEDIUM",
            location_confidence=r.get("location_confidence"),
            needs_location_triage=bool(r.get("needs_location_triage")),
            clarification_attempts=r.get("clarification_attempts") or meta.get("clarification_attempts") or {},
            taluka_prompted=bool(meta.get("taluka_prompted")),
            taluka_id=meta.get("taluka_id"),
            fallback_reason=meta.get("fallback_reason"),
            sensitive=bool(meta.get("sensitive")),
            identity_hiding=bool(meta.get("identity_hiding")),
            intent=r.get("intent") or "NEW_GRIEVANCE",
            is_compound=bool(r.get("is_compound")),
            secondary_category_ids=list(r.get("secondary_category_ids") or []),
            joint_work_order=bool(r.get("joint_work_order")),
            ext_metadata=meta,
        )

    def get_draft(self, draft_id: str) -> DraftRecord | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM intake_drafts WHERE draft_id=%s", (draft_id,)).fetchone()
        return self._row_to_draft(r) if r else None

    def save_draft(self, draft: DraftRecord) -> DraftRecord:
        with self._conn() as c:
            c.execute(
                """UPDATE intake_drafts SET status=%s, stream_token_hash=%s, loop_round=%s,
                   category_id=%s, responsible_department_id=%s, broad_location_taluka=%s,
                   broad_location_locality=%s, urgency=%s, privacy_mode=%s, anon_relay_token=%s,
                   scrubbed_summary=%s, scrubbed_text=%s, pending_questions=%s, missing_fields=%s,
                   language_code=%s, detected_language=%s, intake_confidence=%s, location_confidence=%s,
                   needs_location_triage=%s, clarification_attempts=%s, intent=%s, is_compound=%s,
                   secondary_category_ids=%s, joint_work_order=%s, ext_metadata=%s,
                   updated_at=now() WHERE draft_id=%s""",
                (_s(draft.status), draft.stream_token_hash, draft.loop_round, draft.category_id,
                 draft.responsible_department_id, draft.broad_location_taluka, draft.broad_location_locality,
                 _s(draft.urgency), _s(draft.privacy_mode), draft.anon_relay_token, draft.scrubbed_summary,
                 draft.scrubbed_text, Json(draft.pending_questions), Json(draft.missing_fields),
                 draft.language_code, draft.detected_language, draft.intake_confidence,
                 draft.location_confidence, draft.needs_location_triage, Json(draft.clarification_attempts),
                 draft.intent, draft.is_compound, draft.secondary_category_ids, draft.joint_work_order,
                 Json({
                     **(draft.ext_metadata or {}),
                     "taluka_prompted": draft.taluka_prompted,
                     "clarification_attempts": draft.clarification_attempts,
                     "detected_language": draft.detected_language,
                     "taluka_id": draft.taluka_id,
                     "fallback_reason": draft.fallback_reason,
                     "sensitive": draft.sensitive,
                     "identity_hiding": draft.identity_hiding,
                 }),
                 draft.draft_id),
            )
        return draft

    def get_draft_by_idempotency(self, idempotency_key: str) -> DraftRecord | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM intake_drafts WHERE idempotency_key=%s LIMIT 1",
                          (idempotency_key,)).fetchone()
        return self._row_to_draft(r) if r else None

    def next_grievance_id(self, year: int) -> str:
        with self._conn() as c:
            r = c.execute(
                "SELECT grievance_id FROM grievances WHERE grievance_id LIKE %s ORDER BY grievance_id DESC LIMIT 1",
                (f"GRV-{year}-%",),
            ).fetchone()
        n = (int(r["grievance_id"].split("-")[-1]) + 1) if r else 1
        return f"GRV-{year}-{n:06d}"

    def create_grievance(self, g: GrievanceRecord) -> GrievanceRecord:
        with self._conn() as c:
            c.execute(
                """INSERT INTO grievances
                   (grievance_id, draft_id, category_id, responsible_department_id, broad_location_taluka,
                    broad_location_locality, priority, privacy_mode, anon_relay_token, sensitive,
                    identity_hiding, scrubbed_summary, complaint_text, status, langfuse_trace_url,
                    submitted_at, updated_at, language_code, detected_language, intake_confidence,
                    location_confidence, needs_location_triage, is_compound, secondary_category_ids,
                    joint_work_order, ext_metadata)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (g.grievance_id, g.draft_id, g.category_id, g.responsible_department_id, g.broad_location_taluka,
                 g.broad_location_locality, _s(g.priority), _s(g.privacy_mode), g.anon_relay_token, g.sensitive,
                 g.identity_hiding, g.scrubbed_summary, g.scrubbed_summary, _s(g.status), g.langfuse_trace_url,
                 g.submitted_at, g.updated_at, g.detected_language, g.detected_language, g.intake_confidence,
                 g.location_confidence, g.needs_location_triage, g.is_compound, g.secondary_category_ids,
                 g.joint_work_order, Json(g.ext_metadata or {})),
            )
        return g

    def get_grievance(self, grievance_id: str) -> GrievanceRecord | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM grievances WHERE grievance_id=%s", (grievance_id,)).fetchone()
        if not r:
            return None
        return GrievanceRecord(
            grievance_id=r["grievance_id"], draft_id=str(r["draft_id"]) if r["draft_id"] else None,
            category_id=r["category_id"], responsible_department_id=r["responsible_department_id"],
            broad_location_taluka=r["broad_location_taluka"], broad_location_locality=r["broad_location_locality"],
            priority=Urgency(r["priority"]), privacy_mode=PrivacyMode(r["privacy_mode"]),
            anon_relay_token=r["anon_relay_token"], sensitive=r["sensitive"], identity_hiding=r["identity_hiding"],
            scrubbed_summary=r["scrubbed_summary"], status=GrievanceStatus(r["status"]),
            langfuse_trace_url=r["langfuse_trace_url"], submitted_at=r["submitted_at"], updated_at=r["updated_at"],
            detected_language=r.get("detected_language"),
            intake_confidence=r.get("intake_confidence"),
            location_confidence=r.get("location_confidence"),
            needs_location_triage=bool(r.get("needs_location_triage")),
            is_compound=bool(r.get("is_compound")),
            secondary_category_ids=list(r.get("secondary_category_ids") or []),
            joint_work_order=bool(r.get("joint_work_order")),
            taluka_id=r.get("taluka_id"),
            ext_metadata=r.get("ext_metadata") or {},
        )

    def save_grievance(self, g: GrievanceRecord) -> GrievanceRecord:
        with self._conn() as c:
            c.execute("UPDATE grievances SET status=%s, updated_at=now() WHERE grievance_id=%s",
                      (_s(g.status), g.grievance_id))
        return g

    def add_receipt(self, grievance_id: str, raw_token: str, expires_at: datetime) -> ReceiptRecord:
        th = hash_token(raw_token)
        with self._conn() as c:
            c.execute(
                "INSERT INTO receipt_tokens (grievance_id, token_hash, expires_at) VALUES (%s,%s,%s)",
                (grievance_id, th, expires_at),
            )
        return ReceiptRecord(grievance_id=grievance_id, token_hash=th,
                             created_at=datetime.now(timezone.utc), expires_at=expires_at)

    def verify_receipt(self, grievance_id: str, raw_token: str) -> bool:
        with self._conn() as c:
            rows = c.execute(
                "SELECT token_hash FROM receipt_tokens WHERE grievance_id=%s AND revoked=false AND expires_at > now()",
                (grievance_id,),
            ).fetchall()
        return any(verify_token(raw_token, row["token_hash"]) for row in rows)

    def add_audit(self, record: AuditRecord) -> AuditRecord:
        with self._conn() as c:
            c.execute(
                """INSERT INTO audit_logs (actor, action, draft_id, grievance_id, scrubbed_input, model_meta, created_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (record.actor, record.action, record.draft_id, record.grievance_id,
                 record.scrubbed_input, Json(record.model_meta), record.created_at),
            )
        return record


__all__ = ["PostgresRepository"]
