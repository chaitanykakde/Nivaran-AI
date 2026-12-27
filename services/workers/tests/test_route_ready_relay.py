"""route.ready relay publishes each PENDING row once."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORKER = ROOT / "services" / "outbox-dispatcher" / "worker.py"


def _load_worker():
    spec = importlib.util.spec_from_file_location("outbox_dispatcher_worker", WORKER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, store):
        self.store = store

    def execute(self, sql, params=None):
        text = " ".join(sql.split())
        if "FROM outbox_events" in text and "relayed_at IS NULL" in text:
            pending = [row for row in self.store if row["relayed_at"] is None]
            return _Result(
                [(row["event_id"], row["payload"], row["idempotency_key"]) for row in pending]
            )
        if text.startswith("UPDATE outbox_events SET relayed_at"):
            event_id = params[0]
            for row in self.store:
                if row["event_id"] == event_id:
                    row["relayed_at"] = "now"
            return _Result([])
        raise AssertionError(text)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _Sqs:
    def __init__(self):
        self.sent = []

    def send_message(self, **kwargs):
        self.sent.append(kwargs)
        return {"MessageId": f"m{len(self.sent)}"}


def test_route_ready_relay_is_idempotent(monkeypatch):
    worker = _load_worker()
    store = [
        {
            "event_id": "evt-1",
            "payload": {"grievance_id": "GRV-2026-000001"},
            "idempotency_key": "route:GRV-2026-000001:v1",
            "relayed_at": None,
        }
    ]
    sqs = _Sqs()
    monkeypatch.setenv("SQS_ROUTE_READY_URL", "https://sqs.example/route-ready")
    monkeypatch.setattr(worker, "connect", lambda: _Conn(store))
    monkeypatch.setitem(sys.modules, "boto3", type("Boto", (), {"client": staticmethod(lambda *a, **k: sqs)}))

    first = worker.relay_route_ready()
    second = worker.relay_route_ready()

    assert first == 1
    assert second == 0
    assert len(sqs.sent) == 1
    assert store[0]["relayed_at"] == "now"


def test_route_ready_relay_noop_without_queue(monkeypatch):
    worker = _load_worker()
    monkeypatch.delenv("SQS_ROUTE_READY_URL", raising=False)
    assert worker.relay_route_ready() == 0


def test_submission_relay_retries_without_losing_the_committed_event(monkeypatch):
    worker = _load_worker()
    event = {"event_id": "submission-event", "payload": {"grievance_id": "GRV-2026-000001"}}
    row = {"due": True, "sent": False, "retries": 0}

    class SubmissionConnection(_Conn):
        def execute(self, sql, params=None):
            text = " ".join(sql.split())
            if "SELECT event_id, payload FROM outbox_events" in text:
                return _Result([("outbox-id", event)] if row["due"] and not row["sent"] else [])
            if "SET retry_count = retry_count + 1" in text:
                row["retries"] += 1
                row["due"] = False
            elif "SET status = 'SENT'" in text:
                row["sent"] = True
            else:
                raise AssertionError(text)
            return _Result([])

    class FlakySqs(_Sqs):
        def send_message(self, **kwargs):
            if not row["retries"]:
                raise ConnectionError("temporarily unavailable")
            return super().send_message(**kwargs)

    sqs = FlakySqs()
    monkeypatch.setenv("NIVARAN_SQS_URL", "https://sqs.example/submissions")
    monkeypatch.setattr(worker, "connect", lambda: SubmissionConnection([]))
    monkeypatch.setitem(sys.modules, "boto3", type("Boto", (), {"client": staticmethod(lambda *a, **k: sqs)}))

    assert worker.relay_grievance_submissions() == 0
    assert row["retries"] == 1 and not row["sent"]
    row["due"] = True
    assert worker.relay_grievance_submissions() == 1
    assert worker.relay_grievance_submissions() == 0
    assert len(sqs.sent) == 1
    assert row["sent"]
