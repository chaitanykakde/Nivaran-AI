"""Domain layer: records, repository, SQS publisher, classifier, draft service.

(Maps to the blueprint's ``services/`` layer; named ``domain`` here to avoid
shadowing the monorepo's top-level ``services/`` directory on import.)
"""

from .classify import ClassifyResult, classify, extract_taluka
from .publisher import InMemoryPublisher, Publisher, SqsPublisher, build_default_publisher
from .records import AuditRecord, DraftRecord, GrievanceRecord, ReceiptRecord
from .repository import InMemoryRepository, Repository

__all__ = [
    "ClassifyResult",
    "classify",
    "extract_taluka",
    "Publisher",
    "InMemoryPublisher",
    "SqsPublisher",
    "build_default_publisher",
    "DraftRecord",
    "GrievanceRecord",
    "ReceiptRecord",
    "AuditRecord",
    "Repository",
    "InMemoryRepository",
]
