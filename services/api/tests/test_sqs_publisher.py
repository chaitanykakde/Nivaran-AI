"""Real SQS publisher envelope test with a mocked boto3 client (no network)."""

from __future__ import annotations

import json

from nivaran_contracts import GrievanceSubmittedEvent, GrievanceSubmittedPayload

from domain.publisher import SqsPublisher


class FakeSQS:
    def __init__(self):
        self.sent = []

    def send_message(self, QueueUrl, MessageBody):
        self.sent.append((QueueUrl, MessageBody))
        return {"MessageId": "msg-123"}


def test_sqs_publisher_sends_grievance_submitted_envelope():
    fake = FakeSQS()
    pub = SqsPublisher("https://sqs.ap-south-1.amazonaws.com/661753830604/grievance-submitted", client=fake)
    ev = GrievanceSubmittedEvent(payload=GrievanceSubmittedPayload(
        grievance_id="GRV-2026-000001", draft_id="d1", category_id="C004", department_id="D003",
        priority="HIGH", sensitive=False,
    ))
    mid = pub.publish(ev)
    assert mid == "msg-123"
    assert len(fake.sent) == 1
    url, body = fake.sent[0]
    assert url.endswith("grievance-submitted")
    doc = json.loads(body)
    assert doc["event_type"] == "grievance.submitted"
    assert doc["schema_version"] == "1.0"
    assert doc["payload"]["grievance_id"] == "GRV-2026-000001"
    assert doc["payload"]["department_id"] == "D003"
