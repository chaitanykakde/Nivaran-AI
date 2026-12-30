# Remaining work against the seven HackFusion extensions

This checklist concerns the seven supplied extensions. Government launch checks
are a separate scope. Native Flutter is excluded at the user's request.

| Extension | Implemented evidence | Remaining acceptance work |
| --- | --- | --- |
| 1. Live policy and schema | Strict atomic V2–V4 snapshots, local routes, dynamic questions, original-age deadlines and open-case refresh; 24,000 independent policy comparisons passed. | Capture one continuous officer/citizen demonstration of an open case through V2, rejected V3, valid V3 and V4. Preserve earlier case history. |
| 2. Adversarial inputs | Complaint-preserving intake safeguards, policy/permission checks, protected displays, and synthetic injection smoke checks. | Broaden demonstrations to malicious retrieved records and verify both retained complaint and blocked unauthorized actions in the displayed audit. |
| 3. Department dependencies and loops | Linked tasks, predecessor gates, stable task transfer identity and unchanged A→B→A loop protection. | Demonstrate water/electricity in parallel, road blocked, loop stopped and named responsible staff in the finished portals. |
| 4. Field verification | Before/after handling, fingerprints, conservative crop/resize and quality findings, location uncertainty and human-review outcomes. | Broader realistic photo testing, especially transformed reuse across cases and unreliable location/time information. Current checks do not prove authenticity or physical repair. |
| 5. Silence and connectivity | Saved drafts, explicit-confirmation queue, receipt recovery, duplicate prevention, in-app reminders and urgent attention flags. | Final combined browser demonstration of disconnect/reconnect and a silent urgent citizen. External SMS/email reminders are not established by these in-app checks. |
| 6. Recurrence and possible causes | Cited older resolved incidents at the recorded locality, distinct incident counting and qualified preventive recommendations. | Demonstrate duplicate reports versus separate incidents months apart; validate cross-category water/road examples and readable officer output. Counts alone do not establish root cause. |
| 7. Reopening and escalation | Same-case reopen, duty/supervisor/senior timers, trigger deduplication and intervention flags. Local Duty/Supervisor/Senior logins, level-specific inboxes and recorded forwarding are now tested. | Account change deployed and 84 responsibility mappings provisioned. Local same-case simulated-deadline demonstration passed; real staff credential distribution and pilot acceptance remain. |

Existing department permission role remains OFFICER. A separate department_level
identifies DUTY, SUPERVISOR or SENIOR, preserving existing agent and work-order
permissions. Addressal Officer remains RESOLVING_OFFICER. Each designation has a
separate login but uses the same department portal and work tools. Normal policy
activation never creates accounts, changes passwords or grants staff permissions.

## Local department-account verification

- Addressal permissions and agent permission role remain unchanged.
- Existing department accounts default to Duty; separate Supervisor/Senior accounts share their department work tools.
- 28 local departments have explicit responsibility mappings. New passwords were generated privately; existing passwords were preserved.
- New accounts inherit the existing duty account's taluka/sensitive access where available; otherwise sensitive access defaults off.
- The current officer can forward an active case with a reason. Repeating the same request does not advance twice.
- Final intervention remains visible to the Addressal Officer; ordinary department inboxes are filtered by responsibility level.
- Local verification: 1,026 expanded regression checks passed (42 optional environment skips), 37 React acceptance checks passed, admin production build passed.
- Real local login/API checks and shared portal checks passed for all three levels.
- Department-account changes are deployed at implementation commit 070c550. See END_TO_END_VERIFICATION.md for local and cloud evidence and remaining operational limits.

Provision after migrations using `scripts/provision_department_officers.py --credentials-file <private-file>`. Within this repository, the file must be under ignored `.local/`. Account provisioning is explicit and separate from policy activation. Do not reseed a live database or publish credential files.
