"""Repository interface + offline in-memory implementation.

The in-memory repo keeps Part 1 fully runnable and testable without a database.
A Postgres-backed repository (psycopg) implementing the same interface is a
later pass; routers/services depend only on the abstract interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone

from nivaran_contracts import hash_token, verify_token

from .records import AttachmentRecord, AuditRecord, DraftRecord, GrievanceRecord, ReceiptRecord


class Repository(ABC):
    # drafts
    @abstractmethod
    def create_draft(self, draft: DraftRecord) -> DraftRecord: ...
    @abstractmethod
    def get_draft(self, draft_id: str) -> DraftRecord | None: ...
    @abstractmethod
    def save_draft(self, draft: DraftRecord) -> DraftRecord: ...
    @abstractmethod
    def get_draft_by_idempotency(self, idempotency_key: str) -> DraftRecord | None: ...

    # grievances
    @abstractmethod
    def next_grievance_id(self, year: int) -> str: ...
    @abstractmethod
    def create_grievance(self, grievance: GrievanceRecord) -> GrievanceRecord: ...
    @abstractmethod
    def get_grievance(self, grievance_id: str) -> GrievanceRecord | None: ...
    @abstractmethod
    def save_grievance(self, grievance: GrievanceRecord) -> GrievanceRecord: ...

    # receipts
    @abstractmethod
    def add_receipt(self, grievance_id: str, raw_token: str, expires_at: datetime) -> ReceiptRecord: ...
    @abstractmethod
    def verify_receipt(self, grievance_id: str, raw_token: str) -> bool: ...

    # audit
    @abstractmethod
    def add_audit(self, record: AuditRecord) -> AuditRecord: ...

    def case_activity(self, grievance_id: str) -> tuple[list[dict], list[dict]]:
        """(department tasks, audit steps) used to build the citizen's timeline."""
        return [], []

    # attachments
    def add_attachment(self, record: AttachmentRecord) -> AttachmentRecord:
        raise NotImplementedError

    def get_attachment(self, attachment_id: str) -> AttachmentRecord | None:
        return None

    def list_attachments_for_draft(self, draft_id: str) -> list[AttachmentRecord]:
        return []

    def list_attachments_for_grievance(self, grievance_id: str) -> list[AttachmentRecord]:
        return []

    def link_attachments_to_grievance(self, draft_id: str, grievance_id: str) -> None:
        return None

    def delete_attachment(self, attachment_id: str, draft_id: str) -> AttachmentRecord | None:
        return None


class InMemoryRepository(Repository):
    def __init__(self) -> None:
        self._drafts: dict[str, DraftRecord] = {}
        self._by_idem: dict[str, str] = {}  # idempotency_key -> draft_id
        self._grievances: dict[str, GrievanceRecord] = {}
        self._receipts: list[ReceiptRecord] = []
        self._audits: list[AuditRecord] = []
        self._seq: dict[int, int] = {}  # year -> last number
        self._attachments: dict[str, AttachmentRecord] = {}

    # drafts
    def create_draft(self, draft: DraftRecord) -> DraftRecord:
        self._drafts[draft.draft_id] = draft
        self._by_idem[draft.idempotency_key] = draft.draft_id
        return draft

    def get_draft(self, draft_id: str) -> DraftRecord | None:
        return self._drafts.get(draft_id)

    def save_draft(self, draft: DraftRecord) -> DraftRecord:
        draft.updated_at = datetime.now(timezone.utc)
        self._drafts[draft.draft_id] = draft
        return draft

    def get_draft_by_idempotency(self, idempotency_key: str) -> DraftRecord | None:
        draft_id = self._by_idem.get(idempotency_key)
        return self._drafts.get(draft_id) if draft_id else None

    # grievances
    def next_grievance_id(self, year: int) -> str:
        self._seq[year] = self._seq.get(year, 0) + 1
        return f"GRV-{year}-{self._seq[year]:06d}"

    def create_grievance(self, grievance: GrievanceRecord) -> GrievanceRecord:
        self._grievances[grievance.grievance_id] = grievance
        return grievance

    def get_grievance(self, grievance_id: str) -> GrievanceRecord | None:
        return self._grievances.get(grievance_id)

    def save_grievance(self, grievance: GrievanceRecord) -> GrievanceRecord:
        grievance.updated_at = datetime.now(timezone.utc)
        self._grievances[grievance.grievance_id] = grievance
        return grievance

    # citizen ownership (registered-citizen self-service)
    def list_grievances_by_citizen(self, citizen_id: str) -> list[GrievanceRecord]:
        return [g for g in self._grievances.values() if getattr(g, "citizen_id", None) == citizen_id]

    def link_grievance_citizen(self, grievance_id: str, citizen_id: str) -> None:
        g = self._grievances.get(grievance_id)
        if g is not None:
            g.citizen_id = citizen_id
            g.updated_at = datetime.now(timezone.utc)

    # receipts  (store ONLY the SHA-256 hash, never the raw token)
    def add_receipt(self, grievance_id: str, raw_token: str, expires_at: datetime) -> ReceiptRecord:
        rec = ReceiptRecord(
            grievance_id=grievance_id,
            token_hash=hash_token(raw_token),
            created_at=datetime.now(timezone.utc),
            expires_at=expires_at,
        )
        self._receipts.append(rec)
        return rec

    def verify_receipt(self, grievance_id: str, raw_token: str) -> bool:
        now = datetime.now(timezone.utc)
        for rec in self._receipts:
            if rec.grievance_id != grievance_id or rec.revoked:
                continue
            if rec.expires_at and rec.expires_at < now:
                continue
            if verify_token(raw_token, rec.token_hash):
                return True
        return False

    # audit
    def add_audit(self, record: AuditRecord) -> AuditRecord:
        self._audits.append(record)
        return record

    def add_attachment(self, record: AttachmentRecord) -> AttachmentRecord:
        self._attachments[record.id] = record
        return record

    def get_attachment(self, attachment_id: str) -> AttachmentRecord | None:
        return self._attachments.get(attachment_id)

    def list_attachments_for_draft(self, draft_id: str) -> list[AttachmentRecord]:
        return [item for item in self._attachments.values() if item.draft_id == draft_id]

    def list_attachments_for_grievance(self, grievance_id: str) -> list[AttachmentRecord]:
        return [item for item in self._attachments.values() if item.grievance_id == grievance_id]

    def link_attachments_to_grievance(self, draft_id: str, grievance_id: str) -> None:
        for item in self._attachments.values():
            if item.draft_id == draft_id:
                item.grievance_id = grievance_id

    def delete_attachment(self, attachment_id: str, draft_id: str) -> AttachmentRecord | None:
        item = self._attachments.get(attachment_id)
        if item is None or item.draft_id != draft_id or item.grievance_id is not None:
            return None
        return self._attachments.pop(attachment_id, None)

    # test helpers
    @property
    def audits(self) -> list[AuditRecord]:
        return list(self._audits)


__all__ = ["Repository", "InMemoryRepository"]
