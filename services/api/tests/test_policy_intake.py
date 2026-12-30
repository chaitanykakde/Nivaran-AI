"""Policy questions cannot bypass existing consent/location/privacy checks."""
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from domain.draft_service import DraftService, DraftServiceError
from domain.records import DraftRecord
from domain.repository import InMemoryRepository
from domain.publisher import InMemoryPublisher
from nivaran_catalog.policy_evaluator import PolicyEvaluator
from nivaran_catalog.policy_snapshots import CONFIG_FILES, validate_snapshot
from nivaran_contracts import DraftStatus, ReplyRequest
from nivaran_contracts.schemas import PolicyAnswersRequest

FIXTURES = Path(__file__).resolve().parents[3]/'packages/catalog/tests/fixtures/policy_updates'


def engine(version):
    validation = validate_snapshot(version,{name:(FIXTURES/version/name).read_bytes() for name in CONFIG_FILES})
    snapshot = validation.snapshot
    return PolicyEvaluator.from_record({'version':version,'checksum':snapshot.checksum,'document':snapshot.document})


def setup(version='V3',category='C001'):
    repo = InMemoryRepository()
    selected = [engine(version)]
    service = DraftService(repo,InMemoryPublisher(),policy_loader=lambda:selected[0])
    draft = repo.create_draft(DraftRecord(draft_id=str(uuid4()),channel='WEB',idempotency_key=str(uuid4()),
                created_at=datetime.now(timezone.utc),status=DraftStatus.AWAITING_CONFIRM,category_id=category,responsible_department_id='D001',
                broad_location_taluka='Loha',taluka_id='T009',address='Municipal school main entrance',
                nearby_landmark='Municipal school main entrance',scrubbed_summary='A pothole damages cars on this road.'))
    return service,repo,draft,selected


def test_new_required_fields_gate_confirm_and_false_is_valid():
    service,repo,draft,_ = setup()
    response = service.resume(draft)
    assert response.status == DraftStatus.NEEDS_INFO
    assert [error.field_id for error in response.field_errors] == ['access_blocked']
    with pytest.raises(DraftServiceError) as error:
        service.confirm(draft)
    assert error.value.status_code == 409
    updated = service.policy_answers(draft,PolicyAnswersRequest(policy_answers={'access_blocked':False}))
    assert updated.status == DraftStatus.AWAITING_CONFIRM
    receipt = service.confirm(draft)
    assert receipt.policy_version == 'V3'
    assert repo.get_grievance(receipt.grievance_id).ext_metadata['policy_answers']['access_blocked'] is False


def test_changed_version_requires_review_again_and_same_draft_is_retained():
    service,repo,draft,selected = setup('V2')
    assert service.resume(draft).status == DraftStatus.AWAITING_CONFIRM
    selected[0] = engine('V4')
    with pytest.raises(DraftServiceError) as error:
        service.confirm(draft)
    assert error.value.status_code == 409
    assert repo.get_draft(draft.draft_id).status == DraftStatus.NEEDS_INFO
    assert not repo._grievances
    response = service.policy_answers(draft,PolicyAnswersRequest(policy_answers={'access_blocked':False,'days_seen':3}))
    assert response.status == DraftStatus.AWAITING_CONFIRM
    assert service.confirm(draft).policy_version == 'V4'


def test_invalid_boolean_is_rejected_without_coercion_and_null_clears_answer():
    service,_,draft,_ = setup()
    service.resume(draft)
    invalid = service.policy_answers(draft,PolicyAnswersRequest(policy_answers={'access_blocked':'false'}))
    assert invalid.field_errors[0].code == 'invalid'
    assert invalid.status == DraftStatus.NEEDS_INFO
    valid = service.policy_answers(draft,PolicyAnswersRequest(policy_answers={'access_blocked':False}))
    assert not valid.field_errors
    cleared = service.policy_answers(draft,PolicyAnswersRequest(policy_answers={'access_blocked':None}))
    assert cleared.field_errors and cleared.status == DraftStatus.NEEDS_INFO


def test_voice_text_can_answer_boolean_followup():
    service,_,draft,_ = setup()
    service.resume(draft)
    result = service.reply(draft,ReplyRequest(message_id=str(uuid4()),text='No'))
    assert result.policy_answers['access_blocked'] is False
    assert result.status == DraftStatus.AWAITING_CONFIRM


def test_policy_text_is_scrubbed_and_unknown_fields_rejected():
    service,_,draft,_ = setup('V2')
    service.resume(draft)
    result = service.policy_answers(draft,PolicyAnswersRequest(policy_answers={'landmark':'Call 9876543210 at school'}))
    assert '9876543210' not in result.policy_answers['landmark']
    with pytest.raises(DraftServiceError):
        service.policy_answers(draft,PolicyAnswersRequest(policy_answers={'invented_field':'x'}))


def test_sensitive_intake_can_file_without_delaying_urgent_report():
    service,repo,draft,_ = setup('V4','C060')
    response = service.resume(draft)
    assert response.draft_card.privacy_mode == 'MASKED_RELAY'
    assert response.draft_card.anon_relay_token.startswith('ANON-')
    assert response.status == DraftStatus.AWAITING_CONFIRM
    receipt = service.confirm(draft)
    record = repo.get_grievance(receipt.grievance_id)
    assert record.ext_metadata['policy_decision']['requires_review']
    assert record.sensitive or record.identity_hiding
