from routers.public_ai_logs import MASK, summary


def test_public_summary_uses_allowlist_and_masks_location_and_category():
    source = dict(grievance_code="GRV-TEST", incident_code="INC-TEST", category_code="C017",
                  category_name="Hidden category", taluka_name="Hidden place", routing_lane="HUMAN_QUEUE",
                  status="OPEN", is_privacy_shielded=True, total_pipeline_ms=None, created_at=None,
                  raw_address="Sensitive address", receipt_token="secret", scrubbed_summary="Complaint")
    result = summary(source)
    assert result["category_name"] == result["taluka_name"] == MASK
    assert result["category_code"] is None
    assert {"raw_address","receipt_token","scrubbed_summary"}.isdisjoint(result)


def test_public_recent_and_linked_traces_over_http():
    from datetime import datetime
    import os
    from urllib.parse import urlsplit

    import httpx
    import pytest

    base = os.getenv("NIVARAN_PUBLIC_TEST_URL")
    if not base:
        pytest.skip("Requires the local public transparency API")
    assert urlsplit(base).hostname in {"localhost","127.0.0.1","::1"}
    with httpx.Client(base_url=base,timeout=5) as client:
        root = "/api/public/ai-logs"
        response = client.get(root+"/recent",params={"limit":10})
        response.raise_for_status()
        rows = response.json()["grievances"]
        assert len(rows)<=10
        chronology = [(datetime.fromisoformat(row["created_at"]),row["grievance_code"]) for row in rows]
        assert chronology==sorted(chronology,reverse=True)
        for row in rows:
            detail = client.get(root+"/"+row["grievance_code"])
            detail.raise_for_status()
            result=detail.json()["grievance"]
            assert result["incident_code"]==row["incident_code"]
            assert {"receipt_token","raw_address","scrubbed_summary"}.isdisjoint(result)
            if row["is_privacy_shielded"]:
                assert result["taluka_name"]==MASK
