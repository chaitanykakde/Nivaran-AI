"""Opt-in negative vision check with repository demo images; no database writes."""

import importlib.util
import json
import os
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
for p in (
    ROOT,
    ROOT / "services/api",
    ROOT / "packages/contracts",
    ROOT / "packages/catalog",
    ROOT / "packages/db",
):
    sys.path.insert(0, str(p))


def main():
    if os.getenv("NIVARAN_LIVE_MODEL_TEST") != "1":
        raise SystemExit("Explicit live-model flag required")
    os.environ["LANGFUSE_ENABLED"] = "0"
    from agents.vision import backend

    if not backend():
        print(
            json.dumps(
                {
                    "vision_configured": False,
                    "tested": False,
                    "scope": "No approved vision model configured; no accuracy claim",
                }
            )
        )
        return 0
    spec = importlib.util.spec_from_file_location(
        "live_vision_worker", ROOT / "services/judge-worker/worker.py"
    )
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    from domain.attachment_store import get_attachment_store

    with tempfile.TemporaryDirectory(prefix="nivaran-vision-check-") as directory:
        os.environ.update(
            STORAGE_BACKEND="local",
            LOCAL_UPLOAD_DIR=directory,
            NIVARAN_WORKFLOW_REVIEW="1",
        )
        store = get_attachment_store()
        photos = []
        for name in [
            "impact-road.jpg",
            os.getenv("NIVARAN_VISION_AFTER", "impact-water.jpg"),
        ]:
            data = (ROOT / "apps/web/public/images" / name).read_bytes()
            photos.append(
                {
                    "id": str(uuid4()),
                    "storage_key": store.save(
                        "synthetic-vision-check", data, "image/jpeg"
                    ),
                    "image_sha256": None,
                    "normalized_pixel_sha256": None,
                    "uploaded_at": datetime.now(UTC),
                    "intake_image_summary": None,
                }
            )
        brief = {
            "expected_solution": "Same damaged road is repaired",
            "requires_visual_proof": True,
            "department_checklists": {
                "D001": [
                    {
                        "id": "road",
                        "requirement": "Show the same damaged road before and after repair at the same location",
                        "evidence_kind": "VISUAL",
                    }
                ]
            },
        }
        row = {
            "verification_brief": brief,
            "department_id": "D001",
            "disputed_at": None,
            "policy_evidence_mode": "before_after",
            "completion_note": "Synthetic test claim: the pothole was repaired. Compare the two supplied images; they may not show the same place.",
        }
        began = time.perf_counter()
        verdict, usage = worker._assess(row, [photos[0]], [photos[1]], None)
        passed = (
            verdict.requires_human_review or verdict.verdict == "REVISION_REQUESTED"
        )
        print(
            json.dumps(
                {
                    "vision_configured": True,
                    "tested": True,
                    "passed": passed,
                    "model": usage.model,
                    "verdict": verdict.verdict,
                    "human_review": verdict.requires_human_review,
                    "location_match": verdict.location_match,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "milliseconds": round((time.perf_counter() - began) * 1000, 2),
                    "scope": "Negative check with two different repository demo scenes; no proof of real repair or overall vision accuracy",
                }
            )
        )
        return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
