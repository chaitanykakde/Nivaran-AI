"""New wire IDs do not activate policies or bypass the existing catalog."""
from datetime import datetime, timezone

import pytest

from domain.draft_service import DraftService, DraftServiceError
from domain.intake_catalog import CatalogCategory, IntakeCatalog
from domain.goal_agent import GoalIntakeAgent
from domain.intake_tools import IntakeToolbox
from domain.publisher import InMemoryPublisher, submission_event
from domain.records import DraftRecord, GrievanceRecord
from domain.repository import InMemoryRepository
from nivaran_contracts import DraftStatus, EditRequest, GrievanceSubmittedEvent


def test_existing_category_edit_still_works_with_string_contract():
    repo = InMemoryRepository()
    service = DraftService(repo, InMemoryPublisher())
    draft = repo.create_draft(DraftRecord(draft_id="legacy", channel="WEB", idempotency_key="WEB:legacy", category_id="C001"))
    response = service.edit(draft, EditRequest(category_id="C003"))
    assert response.draft_card.category_id == "C003"
    assert repo.get_draft("legacy").category_id == "C003"


def test_supported_but_inactive_category_rejects_before_mutating_draft():
    repo = InMemoryRepository()
    service = DraftService(repo, InMemoryPublisher())
    draft = repo.create_draft(DraftRecord(draft_id="inactive", channel="WEB", idempotency_key="WEB:inactive", category_id="C001"))
    with pytest.raises(DraftServiceError) as exc:
        service.edit(draft, EditRequest(category_id="C060"))
    assert exc.value.status_code == 422
    assert repo.get_draft("inactive").category_id == "C001"


@pytest.mark.parametrize("category_id,department_id", [("C040", "D021"), ("C050", "D027"), ("C060", "D028")])
def test_injected_current_catalog_can_serialize_extension_draft_and_event(category_id, department_id):
    repo = InMemoryRepository()
    category = CatalogCategory(category_id=category_id, label="Protected demo issue", department_id=department_id,
                               default_priority="HIGH", sensitive=True, identity_hiding=True)
    catalog = IntakeCatalog({category_id: category}, {"Nanded": "T015"})
    toolbox = IntakeToolbox(repo, catalog=catalog)
    agent = GoalIntakeAgent(repo, toolbox=toolbox)
    service = DraftService(repo, InMemoryPublisher(), intake_agent=agent)
    draft = repo.create_draft(DraftRecord(draft_id="extension", channel="WEB", idempotency_key="WEB:extension",
                                        status=DraftStatus.NEEDS_INFO, intent="NEW_GRIEVANCE"))
    response = service.edit(draft, EditRequest(category_id=category_id))
    assert response.draft_card.category_id == category_id
    assert response.draft_card.responsible_department_id == department_id
    assert response.draft_card.privacy_mode == "MASKED_RELAY"
    assert response.draft_card.anon_relay_token.startswith("ANON-")

    grievance = GrievanceRecord(grievance_id="GRV-2026-000001", draft_id=draft.draft_id,
        category_id=category_id, responsible_department_id=department_id,
        sensitive=True, identity_hiding=True, submitted_at=datetime.now(timezone.utc))
    event = submission_event(grievance)
    restored = GrievanceSubmittedEvent.model_validate_json(event.model_dump_json())
    assert restored.payload.category_id == category_id
    assert restored.payload.department_id == department_id
    assert restored.payload.sensitive is True and restored.payload.identity_hiding is True
