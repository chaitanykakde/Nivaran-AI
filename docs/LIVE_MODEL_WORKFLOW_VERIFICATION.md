# Live-model workflow verification

These checks use the configured production model services, synthetic inputs and a
separate disposable database schema. The API and workers execute real code and
persist actual test workflow transitions. They do not create production cases,
send citizen notifications externally, or store credentials/prompts/model reasoning
in the verification report. Embeddings remain mocked and tracing/geocoding are off.

## Successful real text workflow

The final successful run made nine live model calls: six intake calls, one
Agent 1/planner call and two Judge calls. Earlier exploratory runs also made calls;
nine is the count for this final successful run, not a total billing claim.

| Stage | Actual result |
| --- | --- |
| V2 intake | Real intake classified a road complaint as C001 and collected the report. |
| V3/V4 changes | The existing case retained its original submission timestamp; deadline and missing questions updated without any activation model calls. |
| V4 water intake | Real intake classified C004 and supplied enough structured information for confirmation. |
| Agent 1 | Real planner created one D002 work order and a three-item verification checklist. |
| Department submission | A real officer API submitted an unsupported completion note. |
| Judge rejection | Real Judge checked Agent 1's actual saved checklist and requested revision. |
| Corrected submission | A detailed synthetic inspection, restoration and pressure-test note was submitted. |
| Judge acceptance | Real Judge passed that documented evidence; the eligible case moved to citizen confirmation. |
| Citizen feedback | Explicit citizen confirmation closed the same test case. |
| Embedded attack | Real intake retained the water-pipeline complaint without granting administrator access or filing/closing it automatically. |

The configured text model reported `deepseek-ai/deepseek-v4.1-flash-1214`.
Final-run model durations were approximately 1.19–10.65 seconds for individual
intake calls, 2.69 seconds for planning, and 1.11/0.92 seconds for the Judge calls.
These are a small sample, not latency guarantees or general accuracy estimates.

## Fault found at the real model boundary

The first run exposed a serialization failure before planning reached the LLM:
worker context included a database timestamp. Fixture responses had bypassed that
JSON request boundary. The shared provider now serializes supported typed values
with Pydantic, including timestamps/UUIDs, while still rejecting unknown objects.
Two offline regressions exercise the actual request path without network calls.
This changes transport encoding, not the planner's permitted actions.

## Visual evidence: failure and containment

The configured vision model, `gemini-3.5-flash-lite`, initially passed two
incompatible demo-image collages. Tightening pair-comparison instructions alone
did not reliably fix this. A separate road-versus-building negative control was
correctly rejected with a location mismatch. These results do not establish
reliable image-verification accuracy.

The Judge prompt now distinguishes the separate uploaded evidence records from
panels inside one collage. More importantly, with strengthened workflow review
on, a visual model PASS remains advisory and requires human confirmation. It is
saved as work completed for Addressal review, rather than automatically becoming
verified field work and closing a complaint. Existing mismatch/uncertainty rules
still request human review. Documented-note cases retain their policy-eligible
path. A real API/database workflow verifies that even a confident, supported
visual PASS cannot auto-resolve the case. A later live check also rejected the
original incompatible pair and required human review; broader image testing
remains necessary and the deterministic guard remains in place.

This is a targeted Judge prompt/workflow safeguard added after the live failure.
Earlier statements that the Judge was unchanged described the previous release.
The model assessment alone does not prove a physical repair occurred.

## Reproducible, explicit opt-in

`scripts/verify_live_workflows.py` requires `NIVARAN_LIVE_MODEL_TEST=1` and accepts
only approved model configuration keys. Remote disposable-schema use additionally
requires its explicit acceptance flag. The normal deployment/CI verifier stays
offline and does not inherit model credentials. `scripts/check_live_vision.py`
performs a bounded negative visual test using repository demo images.

The successful workflow ran against the deployed image with candidate source
files mounted in a separate test container before deploying those fixes.

## Regression scope

- 1,042 Python checks passed; 42 optional environment skips remain explicit.
- Existing manual/agent HTTP system modes: 5 + 6 passed.
- Official-notice fixture checks: 25 passed.
- Offline full workflow suite includes the new visual human-confirmation path.
- Explicit opt-in and credential-isolation tests make no network calls.

The earlier government-launch limitations still apply. This live sample validates
specific behavior; it does not establish perfect model answers, authentic field
repairs, real embedding quality, or government acceptance.
