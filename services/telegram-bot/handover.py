"""Read-only Telegram handover gate. Never starts/stops a process or exports tokens.

The operator freezes the predecessor, waits for bounded in-flight intake requests
to settle, then invokes this gate on the application database. A failed gate means
resume the predecessor; never discard an unsubmitted session to make rollout pass.
"""
from __future__ import annotations

import argparse
import json
import math
import os

QUIET_SECONDS = 180
MINIMUM_FROZEN_SECONDS = 75

READINESS_SQL = """
SELECT count(*) AS matched_drafts,
       count(*) FILTER (WHERE status NOT IN ('SUBMITTED','EXPIRED')
                         AND expires_at>now()) AS live_unsubmitted,
       count(*) FILTER (WHERE updated_at>now()-(%s * interval '1 second')) AS recent_changes,
       count(*) FILTER (WHERE status='SUBMITTED') AS submitted_drafts
FROM public.intake_drafts
WHERE idempotency_key LIKE 'APP:telegram-%%'
   OR idempotency_key LIKE 'TELEGRAM:telegram-%%'
"""


def evaluate(aggregate, *, predecessor_frozen, frozen_seconds):
    reasons = []
    if predecessor_frozen is not True:
        reasons.append('PREDECESSOR_NOT_FROZEN')
    if (type(frozen_seconds) not in (int, float) or not math.isfinite(frozen_seconds)
            or frozen_seconds < MINIMUM_FROZEN_SECONDS):
        reasons.append('INFLIGHT_GRACE_NOT_ELAPSED')
    for key in ('matched_drafts', 'live_unsubmitted', 'recent_changes', 'submitted_drafts'):
        if type(aggregate.get(key)) is not int or aggregate[key] < 0:
            reasons.append('INVALID_READINESS_AGGREGATE')
            break
    if 'INVALID_READINESS_AGGREGATE' not in reasons:
        if aggregate.get('live_unsubmitted', 0):
            reasons.append('LIVE_DRAFTS_REQUIRE_PREDECESSOR')
        if aggregate.get('recent_changes', 0):
            reasons.append('RECENT_OPERATIONS_REQUIRE_RECHECK')
    return {'ready': not reasons, 'reasons': reasons,
            'quiet_seconds': QUIET_SECONDS, 'minimum_frozen_seconds': MINIMUM_FROZEN_SECONDS,
            'counts': {key: aggregate.get(key) for key in
                       ('matched_drafts', 'live_unsubmitted', 'recent_changes', 'submitted_drafts')}}


def read_aggregate(db):
    db.execute('SET TRANSACTION READ ONLY')
    row = db.execute(READINESS_SQL, (QUIET_SECONDS,)).fetchone()
    if isinstance(row, dict):
        return row
    return dict(zip(('matched_drafts', 'live_unsubmitted', 'recent_changes', 'submitted_drafts'), row))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--predecessor-frozen', action='store_true', help='Operator attests actual /proc process state T')
    parser.add_argument('--frozen-seconds', type=float, default=0, help='Measured monotonic elapsed time since SIGSTOP')
    args = parser.parse_args()
    if not os.getenv('DATABASE_URL'):
        raise SystemExit('Explicit application DATABASE_URL is required')
    try:
        from nivaran_db.conn import connect
        with connect() as db:
            aggregate = read_aggregate(db)
    except Exception:
        raise SystemExit('Read-only readiness query failed; no database details exported') from None
    result = evaluate(aggregate, predecessor_frozen=args.predecessor_frozen, frozen_seconds=args.frozen_seconds)
    print(json.dumps(result))
    raise SystemExit(not result['ready'])


if __name__ == '__main__':
    main()
