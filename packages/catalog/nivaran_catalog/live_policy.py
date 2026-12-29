"""Live pointer reads with immutable-rule caching; never cache the active pointer."""
import json
import os
from functools import lru_cache

from .policy_evaluator import EvaluationContext, PolicyEvaluator
from .talukas import TALUKA_NAMES, taluka_name_for_id


class PolicyRuntimeChanged(ValueError):
    pass


def enabled():
    return os.getenv("NIVARAN_POLICY_RUNTIME", "0") == "1"


@lru_cache(maxsize=4)
def _compile(version, checksum, document):
    return PolicyEvaluator.from_record({"version": version, "checksum": checksum, "document": json.loads(document)})


def current(db=None, *, lock=False, require_ready=True):
    if not enabled():
        return None
    if db is None:
        from nivaran_db.conn import connect
        with connect() as connection:
            return current(connection, lock=lock, require_ready=require_ready)
    cursor = db.execute(
        """SELECT a.version,a.runtime_enabled,v.checksum,v.document FROM policy_active a
           LEFT JOIN policy_versions v ON v.version=a.version WHERE a.singleton=true"""
        + (" FOR SHARE OF a" if lock else "")
    )
    row = cursor.fetchone()
    if not row:
        raise PolicyRuntimeChanged("Policy registry is not initialized")
    if not isinstance(row, dict):
        row = dict(zip([column.name for column in cursor.description], row))
    if row["version"] is None:
        return None
    if require_ready and not row["runtime_enabled"]:
        raise PolicyRuntimeChanged("Apply the active snapshot before serving policy workflows")
    return _compile(row["version"], row["checksum"], json.dumps(row["document"], sort_keys=True))


def metadata(record):
    value = record.get("ext_metadata") or {}
    return json.loads(value) if isinstance(value, str) else dict(value)


def assess(engine, record):
    from .safety_tripwire import alleges_misconduct
    meta = metadata(record)
    taluka = record.get("broad_location_taluka") or taluka_name_for_id(record.get("taluka_id"))
    unmapped = taluka not in TALUKA_NAMES or bool(record.get("needs_location_triage"))
    if taluka not in TALUKA_NAMES:
        taluka = "UNMAPPED"
    status = record.get("status")
    # Runtime-only incident states are not grievance lifecycle values.
    if status in {"WORK_COMPLETED", "READY_FOR_CENTRAL_APPROVAL"}:
        status = "IN_REVIEW"
    return engine.evaluate(category_id=record["category_id"], taluka=taluka,
        submitted_on=record.get("submitted_at") or record["created_at"],
        answers=meta.get("policy_answers", {}), context=EvaluationContext(
            status=status, context_health=record.get("context_health"),
            is_compound=bool(record.get("is_compound")), misconduct=bool(meta.get("misconduct")) or alleges_misconduct(record.get("complaint_text") or record.get("scrubbed_summary") or ""),
            unmapped_location=unmapped, llm_unavailable=meta.get("fallback_reason") == "LLM_UNAVAILABLE",
            prior_sensitive=bool(record.get("sensitive")), prior_identity_hiding=bool(record.get("identity_hiding")),
            prior_review_required=bool(record.get("human_review")) and record.get("routing_reason_code") != "POLICY_INFORMATION_REQUIRED",
            privacy_mode=record.get("privacy_mode") or "ANONYMOUS",
            secondary_category_ids=tuple(record.get("secondary_category_ids") or ()),
        ))
