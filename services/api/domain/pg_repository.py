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
    GrievanceSubmittedEvent,
    PrivacyMode,
    Urgency,
    hash_token,
    verify_token,
)

from .records import AttachmentRecord, AuditRecord, DraftRecord, GrievanceRecord, ReceiptRecord
from .repository import Repository
from .publisher import submission_event


def _s(v):
    return v.value if hasattr(v, "value") else v


class PostgresRepository(Repository):
    submission_outbox = True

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
                    address, nearby_landmark, latitude, longitude, location_source,
                    urgency, privacy_mode, anon_relay_token, scrubbed_summary, scrubbed_text,
                    pending_questions, missing_fields, created_at, updated_at, expires_at,
                    language_code, detected_language, intake_confidence, location_confidence,
                    needs_location_triage, clarification_attempts, intent, is_compound,
                    secondary_category_ids, joint_work_order, ext_metadata)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                           %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (draft.draft_id, draft.channel, draft.idempotency_key, _s(draft.status),
                 draft.stream_token_hash, draft.loop_round, draft.category_id,
                 draft.responsible_department_id, draft.broad_location_taluka, draft.broad_location_locality,
                 draft.address, draft.nearby_landmark, draft.latitude, draft.longitude, draft.location_source,
                 _s(draft.urgency), _s(draft.privacy_mode), draft.anon_relay_token, draft.scrubbed_summary,
                 draft.scrubbed_text, Json(draft.pending_questions), Json(draft.missing_fields),
                 draft.created_at, draft.updated_at, draft.expires_at,
                 draft.language_code, draft.detected_language, draft.intake_confidence,
                 draft.location_confidence, draft.needs_location_triage, Json(draft.clarification_attempts),
                 draft.intent, draft.is_compound, draft.secondary_category_ids, draft.joint_work_order,
                 Json({
                     **(draft.ext_metadata or {}),
                     "taluka_prompted": draft.taluka_prompted,
                     "citizen_id": draft.citizen_id,
                     "clarification_attempts": draft.clarification_attempts,
                     "detected_language": draft.detected_language,
                     "taluka_id": draft.taluka_id,
                     "address": draft.address,
                     "nearby_landmark": draft.nearby_landmark,
                     "latitude": draft.latitude,
                     "longitude": draft.longitude,
                     "location_source": draft.location_source,
                     "location_prompted": draft.location_prompted,
                     "images_prompted": draft.images_prompted,
                     "images_skipped": draft.images_skipped,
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
            address=r.get("address") or meta.get("address"),
            nearby_landmark=r.get("nearby_landmark") or meta.get("nearby_landmark"),
            latitude=r.get("latitude") if r.get("latitude") is not None else meta.get("latitude"),
            longitude=r.get("longitude") if r.get("longitude") is not None else meta.get("longitude"),
            location_source=r.get("location_source") or meta.get("location_source"),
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
            location_prompted=bool(meta.get("location_prompted")),
            images_prompted=bool(meta.get("images_prompted")),
            images_skipped=bool(meta.get("images_skipped")),
            taluka_id=meta.get("taluka_id"),
            fallback_reason=meta.get("fallback_reason"),
            sensitive=bool(meta.get("sensitive")),
            identity_hiding=bool(meta.get("identity_hiding")),
            intent=r.get("intent") or "NEW_GRIEVANCE",
            is_compound=bool(r.get("is_compound")),
            secondary_category_ids=list(r.get("secondary_category_ids") or []),
            joint_work_order=bool(r.get("joint_work_order")),
            citizen_id=meta.get("citizen_id"),
            ext_metadata=meta,
        )

    def account_drafts(self, citizen_id: str) -> list[dict]:
        with self._conn() as db:
            return db.execute(
                """SELECT d.draft_id,d.status,d.updated_at,c.category AS category_label,
                          EXISTS(SELECT 1 FROM draft_reminders r WHERE r.draft_id=d.draft_id
                                 AND r.stage=d.status AND r.activity_at=d.citizen_activity_at
                                 AND r.delivered_at IS NOT NULL) AS reply_requested
                   FROM intake_drafts d LEFT JOIN category_master c USING(category_id)
                   WHERE d.ext_metadata->>'citizen_id'=%s AND d.channel='WEB' AND d.expires_at>now()
                     AND d.status NOT IN ('SUBMITTED','EXPIRED','EXPIRED_TEST')
                   ORDER BY d.updated_at DESC LIMIT 25""", (citizen_id,),
            ).fetchall()

    def reopen_account_draft(self, citizen_id: str, draft_id: str, token: str) -> DraftRecord | None:
        with self._conn() as db:
            row = db.execute(
                """UPDATE intake_drafts SET stream_token_hash=%s
                   WHERE draft_id=%s AND ext_metadata->>'citizen_id'=%s AND channel='WEB' AND expires_at>now()
                     AND status NOT IN ('SUBMITTED','EXPIRED','EXPIRED_TEST') RETURNING *""",
                (hash_token(token), draft_id, citizen_id),
            ).fetchone()
        return self._row_to_draft(row) if row else None

    def get_draft(self, draft_id: str) -> DraftRecord | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM intake_drafts WHERE draft_id=%s", (draft_id,)).fetchone()
        draft = self._row_to_draft(r) if r else None
        if draft is not None:
            from nivaran_catalog.live_policy import current
            from .policy_intake import apply
            reviewed_version = draft.ext_metadata.get("policy_version")
            apply(draft,current())
            if reviewed_version is None:
                draft.ext_metadata.pop("policy_version",None)
            else:
                draft.ext_metadata["policy_version"] = reviewed_version
        return draft

    def save_draft(self, draft: DraftRecord) -> DraftRecord:
        with self._conn() as c:
            saved = c.execute(
                """UPDATE intake_drafts SET status=%s, stream_token_hash=%s, loop_round=%s,
                   category_id=%s, responsible_department_id=%s, broad_location_taluka=%s,
                   broad_location_locality=%s, address=%s, nearby_landmark=%s,
                   latitude=%s, longitude=%s, location_source=%s,
                   urgency=%s, privacy_mode=%s, anon_relay_token=%s,
                   scrubbed_summary=%s, scrubbed_text=%s, pending_questions=%s, missing_fields=%s,
                   language_code=%s, detected_language=%s, intake_confidence=%s, location_confidence=%s,
                   needs_location_triage=%s, clarification_attempts=%s, intent=%s, is_compound=%s,
                   secondary_category_ids=%s, joint_work_order=%s, ext_metadata=%s,
                   updated_at=now() WHERE draft_id=%s AND status <> 'SUBMITTED' RETURNING updated_at""",
                (_s(draft.status), draft.stream_token_hash, draft.loop_round, draft.category_id,
                 draft.responsible_department_id, draft.broad_location_taluka, draft.broad_location_locality,
                 draft.address, draft.nearby_landmark, draft.latitude, draft.longitude, draft.location_source,
                 _s(draft.urgency), _s(draft.privacy_mode), draft.anon_relay_token, draft.scrubbed_summary,
                 draft.scrubbed_text, Json(draft.pending_questions), Json(draft.missing_fields),
                 draft.language_code, draft.detected_language, draft.intake_confidence,
                 draft.location_confidence, draft.needs_location_triage, Json(draft.clarification_attempts),
                 draft.intent, draft.is_compound, draft.secondary_category_ids, draft.joint_work_order,
                 Json({
                     **(draft.ext_metadata or {}),
                     "taluka_prompted": draft.taluka_prompted,
                     "citizen_id": draft.citizen_id,
                     "clarification_attempts": draft.clarification_attempts,
                     "detected_language": draft.detected_language,
                     "taluka_id": draft.taluka_id,
                     "address": draft.address,
                     "nearby_landmark": draft.nearby_landmark,
                     "latitude": draft.latitude,
                     "longitude": draft.longitude,
                     "location_source": draft.location_source,
                     "location_prompted": draft.location_prompted,
                     "images_prompted": draft.images_prompted,
                     "images_skipped": draft.images_skipped,
                     "fallback_reason": draft.fallback_reason,
                     "sensitive": draft.sensitive,
                     "identity_hiding": draft.identity_hiding,
                 }),
                 draft.draft_id),
            ).fetchone()
            if saved:
                draft.updated_at = saved["updated_at"]
        return draft

    def get_draft_by_idempotency(self, idempotency_key: str) -> DraftRecord | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM intake_drafts WHERE idempotency_key=%s LIMIT 1",
                          (idempotency_key,)).fetchone()
        return self._row_to_draft(r) if r else None

    def next_grievance_id(self, year: int) -> str:
        with self._conn() as c:
            return self._next_grievance_id(c, year)

    def _next_grievance_id(self, c, year: int) -> str:
        row = c.execute(
            "SELECT grievance_id FROM grievances WHERE grievance_id LIKE %s ORDER BY grievance_id DESC LIMIT 1",
            (f"GRV-{year}-%",),
        ).fetchone()
        number = int(row["grievance_id"].split("-")[-1]) + 1 if row else 1
        return f"GRV-{year}-{number:06d}"

    def create_grievance(self, g: GrievanceRecord) -> GrievanceRecord:
        with self._conn() as c:
            self._insert_grievance(c, g)
        return g

    def _insert_grievance(self, c, g: GrievanceRecord) -> None:
        c.execute(
            """INSERT INTO grievances
               (grievance_id, draft_id, category_id, responsible_department_id, broad_location_taluka,
                broad_location_locality, address, nearby_landmark, latitude, longitude, location_source,
                taluka_id, priority, privacy_mode, anon_relay_token, sensitive,
                identity_hiding, scrubbed_summary, complaint_text, status, langfuse_trace_url,
                submitted_at, updated_at, language_code, detected_language, intake_confidence,
                location_confidence, needs_location_triage, is_compound, secondary_category_ids,
                joint_work_order, citizen_id, ext_metadata,sla_due_at,human_review)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (g.grievance_id, g.draft_id, g.category_id, g.responsible_department_id, g.broad_location_taluka,
             g.broad_location_locality, g.address, g.nearby_landmark, g.latitude, g.longitude, g.location_source,
             g.taluka_id, _s(g.priority), _s(g.privacy_mode), g.anon_relay_token, g.sensitive,
             g.identity_hiding, g.scrubbed_summary, g.scrubbed_summary, _s(g.status), g.langfuse_trace_url,
             g.submitted_at, g.updated_at, g.detected_language, g.detected_language, g.intake_confidence,
             g.location_confidence, g.needs_location_triage, g.is_compound, g.secondary_category_ids,
             g.joint_work_order, g.citizen_id, Json(g.ext_metadata or {}),g.sla_due_at,
             bool((g.ext_metadata or {}).get("policy_decision",{}).get("requires_review"))),
        )

    def commit_submission(
        self, draft: DraftRecord, grievance: GrievanceRecord, raw_receipt: str, expires_at: datetime
    ) -> GrievanceSubmittedEvent | None:
        year = grievance.submitted_at.year
        with self._conn() as c, c.transaction():
            from nivaran_catalog import live_policy
            engine = live_policy.current(c,lock=True)
            if engine:
                if grievance.ext_metadata.get("policy_version") != engine.version:
                    raise live_policy.PolicyRuntimeChanged("Policy changed during confirmation")
                from dataclasses import asdict
                decision = live_policy.assess(engine,asdict(grievance))
                grievance.responsible_department_id = decision.department_id
                grievance.sla_due_at = decision.sla_due_at
                grievance.sensitive,grievance.identity_hiding = decision.sensitive,decision.identity_hiding
                grievance.privacy_mode = PrivacyMode(decision.privacy_mode)
                grievance.ext_metadata["policy_decision"] = decision.model_dump(mode="json")
            updated = c.execute(
                """
                UPDATE intake_drafts SET status = 'SUBMITTED', stream_token_hash = NULL, updated_at = NOW()
                WHERE draft_id = %s AND status = 'AWAITING_CONFIRM' AND stream_token_hash = %s AND updated_at = %s
                """,
                (draft.draft_id, draft.stream_token_hash, draft.updated_at),
            )
            if updated.rowcount != 1:
                return None
            # Serialize allocation by year so different drafts cannot receive the same tracking ID.
            c.execute("SELECT pg_advisory_xact_lock(43010, %s)", (year,))
            grievance.grievance_id = self._next_grievance_id(c, year)
            gid = grievance.grievance_id
            event = submission_event(grievance)
            self._insert_grievance(c, grievance)
            if draft.channel == "WEB" and grievance.citizen_id and grievance.privacy_mode == PrivacyMode.IDENTIFIED:
                c.execute(
                    """INSERT INTO grievance_citizen_contacts (grievance_id, full_name, mobile_number)
                       SELECT flags.grievance_id, citizen.full_name, citizen.mobile_number
                       FROM grievance_contact_flags flags CROSS JOIN citizens citizen
                       WHERE flags.grievance_id=%s AND NOT flags.withheld AND citizen.citizen_id=%s
                         AND citizen.full_name IS NOT NULL AND citizen.mobile_number IS NOT NULL""",
                    (gid, grievance.citizen_id),
                )
            c.execute("""INSERT INTO submission_operations(draft_id,recovery_hash,grievance_id)
                         VALUES (%s,%s,%s)""",(draft.draft_id,hash_token(raw_receipt),gid))
            from services.tools.escalation import sync_id
            sync_id(c,gid)
            c.execute(
                "UPDATE grievance_attachments SET grievance_id = %s WHERE draft_id = %s",
                (gid, draft.draft_id),
            )
            c.execute(
                "INSERT INTO receipt_tokens (grievance_id, token_hash, expires_at) VALUES (%s, %s, %s)",
                (gid, hash_token(raw_receipt), expires_at),
            )
            c.execute(
                """INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
                   VALUES (%s, %s, 'GRIEVANCE', %s, %s)""",
                (f"submitted:{gid}", event.event_type, gid, Json(event.model_dump(mode="json"))),
            )
            c.execute(
                """INSERT INTO audit_logs (action, draft_id, grievance_id, scrubbed_input)
                   VALUES ('grievance.committed', %s, %s, %s)""",
                (draft.draft_id, gid, draft.scrubbed_summary),
            )
        return event

    def get_grievance(self, grievance_id: str) -> GrievanceRecord | None:
        with self._conn() as c:
            r = c.execute(
                """
                SELECT g.*, i.incident_code AS joined_incident_code, c.sensitive AS current_sensitive,c.identity_hiding AS current_hidden
                FROM grievances g
                LEFT JOIN incidents i ON i.incident_id = g.incident_id
                JOIN category_master c ON c.category_id=g.category_id
                WHERE g.grievance_id = %s
                """,
                (grievance_id,),
            ).fetchone()
        return self._row_to_grievance(r) if r else None

    def draft_reminders(self, draft_id: str):
        from services.tools.reminders import enabled
        if not enabled():
            return []
        with self._conn() as db:
            rows=db.execute("""SELECT r.stage FROM draft_reminders r JOIN intake_drafts d USING (draft_id)
                              WHERE r.draft_id=%s AND r.delivered_at IS NOT NULL
                                AND r.stage=d.status AND r.activity_at=d.citizen_activity_at
                              ORDER BY r.created_at DESC LIMIT 1""",(draft_id,)).fetchall()
        return ["Your report is still saved. Please review it and confirm when you are ready." if row["stage"]=="AWAITING_CONFIRM"
                else "Your report is still saved. Please add the remaining details when you can." for row in rows]

    def recover_submission(self, draft_id: str, token: str):
        with self._conn() as db:
            row=db.execute("""SELECT o.grievance_id FROM submission_operations o JOIN receipt_tokens r USING(grievance_id)
                            WHERE o.draft_id=%s AND o.recovery_hash=%s AND r.token_hash=%s
                              AND r.expires_at>now() AND NOT r.revoked""",(draft_id,hash_token(token),hash_token(token))).fetchone()
        return self.get_grievance(row["grievance_id"]) if row else None

    def escalation_status(self, grievance_id: str):
        from services.tools.escalation import enabled, snapshot
        if not enabled():
            return None
        with self._conn() as db:
            state = snapshot(db,grievance_id)
            if not state:
                return None
            # Citizen projection has no assignment keys or staff/contact identifiers.
            result = {key:state[key] for key in ('level','level_started_at','level_due_at','service_due_at',
                      'policy_version','intervention_required','history')}
            result['notifications'] = db.execute("""SELECT kind,level,level_due_at,delivered_at
                                 FROM escalation_notifications WHERE grievance_id=%s AND audience='CITIZEN'
                                 ORDER BY delivered_at DESC,notification_id LIMIT 50""",(grievance_id,)).fetchall()
            return result

    def list_grievances_by_citizen(self, citizen_id: str, *, limit: int | None = None, offset: int = 0) -> list[GrievanceRecord]:
        with self._conn() as c:
            rows = c.execute(
                """SELECT g.*, c.sensitive AS current_sensitive, c.identity_hiding AS current_hidden
                   FROM grievances g JOIN category_master c USING(category_id) WHERE g.citizen_id=%s
                   ORDER BY g.submitted_at DESC NULLS LAST, g.grievance_id DESC LIMIT %s OFFSET %s""",
                (citizen_id, limit, offset),
            ).fetchall()
        return [self._row_to_grievance(row) for row in rows]

    def count_grievances_by_citizen(self, citizen_id: str) -> int:
        with self._conn() as c:
            return c.execute("SELECT count(*) AS total FROM grievances WHERE citizen_id=%s",
                             (citizen_id,)).fetchone()["total"]

    def link_grievance_citizen(self, grievance_id: str, citizen_id: str) -> bool:
        with self._conn() as c:
            result = c.execute(
                """UPDATE grievances SET citizen_id = %s
                   WHERE grievance_id = %s AND (citizen_id IS NULL OR citizen_id = %s)""",
                (citizen_id, grievance_id, citizen_id),
            )
        return result.rowcount == 1

    def _row_to_grievance(self, r: dict) -> GrievanceRecord:
        from nivaran_catalog.live_policy import enabled
        if enabled() and (r.get("current_sensitive") or r.get("current_hidden")):
            r = {**r,"sensitive":r["sensitive"] or r.get("current_sensitive",False),
                 "identity_hiding":r["identity_hiding"] or r.get("current_hidden",False),"privacy_mode":"MASKED_RELAY"}
        return GrievanceRecord(
            citizen_id=str(r["citizen_id"]) if r.get("citizen_id") else None,
            category_label=None,
            grievance_id=r["grievance_id"], draft_id=str(r["draft_id"]) if r["draft_id"] else None,
            category_id=r["category_id"], responsible_department_id=r["responsible_department_id"],
            broad_location_taluka=r["broad_location_taluka"], broad_location_locality=r["broad_location_locality"],
            address=r.get("address") or (r.get("ext_metadata") or {}).get("address"),
            nearby_landmark=r.get("nearby_landmark") or (r.get("ext_metadata") or {}).get("nearby_landmark"),
            latitude=r.get("latitude") if r.get("latitude") is not None else (r.get("ext_metadata") or {}).get("latitude"),
            longitude=r.get("longitude") if r.get("longitude") is not None else (r.get("ext_metadata") or {}).get("longitude"),
            location_source=r.get("location_source") or (r.get("ext_metadata") or {}).get("location_source"),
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
            dispute_count=int(r.get("dispute_count") or 0),
            resolution_text=r.get("resolution_text"),
            routing_lane=r.get("routing_lane"),
            solver_path=r.get("solver_path"),
            routing_reason_code=r.get("routing_reason_code"),
            sla_due_at=r.get("sla_due_at"),
            resolved_at=r.get("resolved_at"),
            incident_code=r.get("joined_incident_code") or r.get("duplicate_cluster_id"),
            ext_metadata=r.get("ext_metadata") or {},
        )

    def notice_citations(self, grievance_id: str) -> list[dict]:
        from services.tools.notice_read import verified_citations

        with self._conn() as c:
            return verified_citations(c,grievance_id)

    def case_activity(self, grievance_id: str) -> tuple[list[dict], list[dict]]:
        with self._conn() as c:
            tasks = c.execute(
                """SELECT action_type, status, due_at, created_at, updated_at
                   FROM department_tasks WHERE grievance_id = %s ORDER BY created_at""",
                (grievance_id,),
            ).fetchall()
            from domain.incident_desk import enabled

            if enabled():
                orders = c.execute(
                    """SELECT 'department_work' AS action_type,w.status AS work_order_status,
                              w.due_at,w.created_at,w.updated_at,i.status AS incident_status
                       FROM grievances g JOIN incidents i USING(incident_id)
                       JOIN incident_work_orders w ON w.incident_id=i.incident_id AND w.work_round=i.work_round
                       WHERE g.grievance_id=%s AND w.status<>'RETURNED' ORDER BY w.created_at""",
                    (grievance_id,),
                ).fetchall()
                if orders:
                    tasks = orders
            audit = c.execute(
                "SELECT action, created_at FROM audit_logs WHERE grievance_id = %s ORDER BY created_at",
                (grievance_id,),
            ).fetchall()
        return [dict(t) for t in tasks], [dict(a) for a in audit]

    def save_grievance(self, g: GrievanceRecord) -> GrievanceRecord:
        with self._conn() as c:
            c.execute("UPDATE grievances SET status=%s, updated_at=now() WHERE grievance_id=%s",
                      (_s(g.status), g.grievance_id))
        return g

    def has_resolution_proof(self, grievance_id: str) -> bool:
        return any(a.kind == "resolution_proof" for a in self.list_attachments_for_grievance(grievance_id))

    def apply_feedback(self, grievance: GrievanceRecord, status: GrievanceStatus, *, note: str | None = None) -> bool:
        from domain.incident_desk import enabled, split_member
        from security import scrub_text

        if enabled():
            gid = grievance.grievance_id
            disputed = status == GrievanceStatus.DISPUTED
            with self._conn() as c, c.transaction():
                from nivaran_catalog.live_policy import current
                current(c,lock=True)
                incident = c.execute(
                    """SELECT i.* FROM incidents i JOIN grievances g USING (incident_id)
                       WHERE g.grievance_id=%s FOR UPDATE OF i""", (gid,),
                ).fetchone()
                if not incident:
                    return False
                from services.tools.escalation import refresh_before_feedback
                refresh_before_feedback(c,gid)
                row = c.execute(
                    """UPDATE grievances SET status=%s, citizen_feedback=%s,
                       updated_at=now(), dispute_count=dispute_count+%s,
                       dispute_reason=CASE WHEN %s THEN %s ELSE dispute_reason END,
                       disputed_at=CASE WHEN %s THEN now() ELSE disputed_at END
                       WHERE grievance_id=%s AND status=%s AND dispute_count=%s AND incident_id=%s
                       RETURNING grievance_id""",
                    (_s(status), "NOT_SATISFIED" if disputed else "SATISFIED", int(disputed),
                     disputed, scrub_text((note or "Citizen disputed the reported resolution.")[:1500]), disputed,
                     gid,_s(grievance.status),grievance.dispute_count,incident["incident_id"]),
                ).fetchone()
                if not row:
                    return False
                if disputed and incident["member_count"] > 1:
                    split_member(c, incident, row, dispute=True)
                    if not c.execute("""SELECT 1 FROM grievances WHERE incident_id=%s
                                        AND NOT is_historical AND status<>'CLOSED'""",
                                     (incident["incident_id"],)).fetchone():
                        c.execute("UPDATE incidents SET status='CLOSED',updated_at=now() WHERE incident_id=%s",
                                  (incident["incident_id"],))
                elif disputed:
                    c.execute("""UPDATE incidents SET status='REOPENED',routing_lane='HUMAN_QUEUE',
                                  work_round=work_round+1,resolved_at=NULL,joint_work_order=false,updated_at=now()
                                  WHERE incident_id=%s""",(incident["incident_id"],))
                    c.execute("UPDATE joint_work_orders SET status='SUPERSEDED' WHERE incident_id=%s",
                              (incident["incident_id"],))
                    c.execute("""UPDATE grievances SET routing_lane='HUMAN_QUEUE',routing_reason_code='DISPUTE_REOPEN',
                                  solver_path='HUMAN',human_review=true,resolved_at=NULL WHERE grievance_id=%s""",(gid,))
                elif not c.execute("""SELECT 1 FROM grievances WHERE incident_id=%s
                                       AND NOT is_historical AND status<>'CLOSED'""",(incident["incident_id"],)).fetchone():
                    c.execute("UPDATE incidents SET status='CLOSED',updated_at=now() WHERE incident_id=%s",
                              (incident["incident_id"],))
                if disputed:
                    from services.tools.policy_runtime import refresh_incident
                    refreshed = c.execute("SELECT incident_id FROM grievances WHERE grievance_id=%s",(gid,)).fetchone()
                    refresh_incident(c,refreshed["incident_id"])
                    from services.tools.escalation import dispute
                    dispute(c,gid)
                c.execute("""INSERT INTO audit_logs(actor,actor_type,action,grievance_id,incident_id)
                             SELECT 'CITIZEN','SYSTEM_WORKER',%s,grievance_id,incident_id
                             FROM grievances WHERE grievance_id=%s""",
                          ("grievance.feedback.dispute" if disputed else "grievance.feedback.confirm",gid))
                return True

        gid = grievance.grievance_id
        dispute = status == GrievanceStatus.DISPUTED
        with self._conn() as c, c.transaction():
            from nivaran_catalog.live_policy import current
            current(c,lock=True)
            if dispute:
                parent = c.execute("SELECT incident_id FROM grievances WHERE grievance_id=%s",(gid,)).fetchone()
                if parent and parent["incident_id"]:
                    c.execute("SELECT 1 FROM incidents WHERE incident_id=%s FOR UPDATE",(parent["incident_id"],))
            from services.tools.escalation import refresh_before_feedback
            refresh_before_feedback(c,gid)
            row = c.execute(
                """
                UPDATE grievances
                SET status = %s, citizen_feedback = %s, updated_at = NOW(),
                    dispute_count = dispute_count + %s,
                    routing_lane = CASE WHEN %s THEN 'HUMAN_QUEUE' ELSE routing_lane END,
                    routing_reason_code = CASE WHEN %s THEN 'DISPUTE_REOPEN' ELSE routing_reason_code END,
                    solver_path = CASE WHEN %s THEN 'HUMAN' ELSE solver_path END,
                    human_review = human_review OR %s,
                    is_historical = is_historical AND NOT %s,
                    resolved_at = CASE WHEN %s THEN NULL ELSE resolved_at END
                WHERE grievance_id = %s AND status = %s AND dispute_count = %s
                RETURNING responsible_department_id, dispute_count, incident_id, ext_metadata
                """,
                (_s(status), "NOT_SATISFIED" if dispute else "SATISFIED", int(dispute),
                 dispute, dispute, dispute, dispute, dispute, dispute,
                 gid, _s(grievance.status), grievance.dispute_count),
            ).fetchone()
            if row is None:
                return False
            c.execute(
                """INSERT INTO audit_logs (actor, actor_type, action, grievance_id)
                   VALUES ('CITIZEN', 'SYSTEM_WORKER', %s, %s)""",
                ("grievance.feedback.dispute" if dispute else "grievance.feedback.confirm", gid),
            )
            if dispute:
                from services.tools.escalation import dispute as escalate_dispute
                escalate_dispute(c,gid)
            if dispute and row["incident_id"]:
                c.execute(
                    """UPDATE incidents SET status = 'PARTIALLY_RESOLVED', resolved_at = NULL,
                       updated_at = NOW() WHERE incident_id = %s""",
                    (row["incident_id"],),
                )
            if (
                dispute and row["responsible_department_id"]
                and not (row.get("ext_metadata") or {}).get("department_assignment_pending")
            ):
                department_id = row["responsible_department_id"]
                task = c.execute(
                    """
                    INSERT INTO department_tasks (grievance_id, department_id, action_type, notes, due_at)
                    SELECT %s, %s, 'inspection', 'Inspect the reported issue and upload a completion photo.',
                           NOW() + make_interval(days => c.sla_days)
                    FROM grievances g JOIN category_master c USING (category_id)
                    WHERE g.grievance_id = %s
                    RETURNING task_id, due_at
                    """,
                    (gid, department_id, gid),
                ).fetchone()
                c.execute(
                    """UPDATE grievances SET department_task_id = %s, sla_due_at = %s,
                       sla_breached = FALSE WHERE grievance_id = %s""",
                    (task["task_id"], task["due_at"], gid),
                )
                c.execute(
                    """
                    INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
                    VALUES (%s, 'DEPT_DISPATCH', 'GRIEVANCE', %s, %s)
                    ON CONFLICT (idempotency_key) DO NOTHING
                    """,
                    (f"dispute:{gid}:{row['dispute_count']}", gid, Json({
                        "grievance_id": gid, "department_id": department_id,
                        "task_id": str(task["task_id"]), "reason_code": "DISPUTE_REOPEN",
                    })),
                )
            if not dispute:
                c.execute(
                    """INSERT INTO outbox_events (idempotency_key, event_type, aggregate_type, aggregate_id, payload)
                       VALUES (%s, 'REEMBED_RESOLVED', 'GRIEVANCE', %s, %s)
                       ON CONFLICT (idempotency_key) DO NOTHING""",
                    (f"confirmed:{gid}:{row['dispute_count']}", gid, Json({"reason": "citizen_confirmed"})),
                )
        return True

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

    def add_attachment(self, record: AttachmentRecord) -> AttachmentRecord:
        with self._conn() as c:
            c.execute(
                """INSERT INTO grievance_attachments
                   (id, draft_id, grievance_id, storage_key, mime_type, size_bytes, uploaded_at, kind, uploaded_by, caption)
                   VALUES (%s,%s,%s,%s,%s,%s,COALESCE(%s, now()),%s,%s,%s)""",
                (
                    record.id,
                    record.draft_id,
                    record.grievance_id,
                    record.storage_key,
                    record.mime_type,
                    record.size_bytes,
                    record.uploaded_at,
                    record.kind or "citizen",
                    record.uploaded_by,
                    record.caption,
                ),
            )
        return record

    def save_image_summary(self, attachment_id, summary, pixel_hash, status, model):
        with self._conn() as conn:
            conn.execute(
                """UPDATE grievance_attachments SET intake_image_summary=%s,image_sha256=%s,
                   normalized_pixel_sha256=%s,image_summary_status=%s,image_summary_model=%s,image_summary_version=1
                   WHERE id=%s AND kind='citizen'""",
                (Json(summary),summary["image_hash"],pixel_hash,status,model,attachment_id),
            )

    def _row_to_attachment(self, r: dict) -> AttachmentRecord:
        return AttachmentRecord(
            id=str(r["id"]),
            draft_id=str(r["draft_id"]) if r.get("draft_id") else None,
            grievance_id=r.get("grievance_id"),
            storage_key=r["storage_key"],
            mime_type=r["mime_type"],
            size_bytes=int(r["size_bytes"]),
            uploaded_at=r.get("uploaded_at"),
            kind=r.get("kind") or "citizen",
            uploaded_by=r.get("uploaded_by"),
            caption=r.get("caption"),
            incident_id=str(r["incident_id"]) if r.get("incident_id") else None,
            work_order_id=str(r["work_order_id"]) if r.get("work_order_id") else None,
        )

    def get_attachment(self, attachment_id: str) -> AttachmentRecord | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM grievance_attachments WHERE id=%s", (attachment_id,)).fetchone()
        return self._row_to_attachment(r) if r else None

    def list_attachments_for_draft(self, draft_id: str) -> list[AttachmentRecord]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM grievance_attachments WHERE draft_id=%s ORDER BY uploaded_at",
                (draft_id,),
            ).fetchall()
        return [self._row_to_attachment(r) for r in rows]

    def list_attachments_for_grievance(self, grievance_id: str) -> list[AttachmentRecord]:
        from domain.incident_desk import enabled

        if enabled():
            with self._conn() as c:
                rows = c.execute(
                    """SELECT a.* FROM grievance_attachments a JOIN grievances g ON g.grievance_id=%s
                       WHERE (a.grievance_id=g.grievance_id AND a.incident_id IS NULL)
                          OR (a.kind='resolution_proof' AND a.incident_id=g.incident_id
                              AND (g.disputed_at IS NULL OR a.uploaded_at>g.disputed_at)
                              AND (
                                  EXISTS (
                                      SELECT 1 FROM incident_work_orders w JOIN incidents i USING(incident_id)
                                      WHERE w.id=a.work_order_id AND w.work_round=i.work_round
                                        AND w.status IN ('VERIFIED_PASS','WORK_COMPLETED')
                                  )
                                  OR EXISTS (
                                      SELECT 1 FROM audit_logs l JOIN incidents i USING(incident_id)
                                      WHERE i.incident_id=a.incident_id AND a.work_order_id IS NULL
                                        AND l.action='officer.incident_direct_resolution'
                                        AND l.metadata->>'attachment_id'=a.id::text
                                        AND l.metadata->>'work_round'=i.work_round::text
                                  )
                              ))
                       ORDER BY a.uploaded_at""", (grievance_id,),
                ).fetchall()
            return [self._row_to_attachment(row) for row in rows]
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM grievance_attachments WHERE grievance_id=%s ORDER BY uploaded_at",
                (grievance_id,),
            ).fetchall()
        return [self._row_to_attachment(r) for r in rows]

    def link_attachments_to_grievance(self, draft_id: str, grievance_id: str) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE grievance_attachments SET grievance_id=%s WHERE draft_id=%s",
                (grievance_id, draft_id),
            )

    def delete_attachment(self, attachment_id: str, draft_id: str) -> AttachmentRecord | None:
        with self._conn() as c:
            r = c.execute(
                """DELETE FROM grievance_attachments
                   WHERE id=%s AND draft_id=%s AND grievance_id IS NULL
                   RETURNING *""",
                (attachment_id, draft_id),
            ).fetchone()
        return self._row_to_attachment(r) if r else None


__all__ = ["PostgresRepository"]
