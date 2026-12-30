# Adapter handover status

Voice handover is deployed as recorded below. Email and Telegram changes remain
tested preparation; their existing polling processes have not changed generation.

Telegram now retains an existing draft after a temporary reply failure instead
of starting another complaint. Stream fallback uses the same message ID and a
client-generated access token so a lost response can recover the same draft.
The changed retry paths log neither raw transcripts nor stream-token query
strings. External bot tests use fixtures, not real citizen chats.

The voice candidate supports an optional `VAPI_LEGACY_URL` plus
`VAPI_CUTOVER_AT` (epoch seconds). Both must be supplied together. The predecessor
must be an HTTP numeric loopback origin or a private IP address that the adapter
verifies is bound to the same machine. Hostnames, public IPs, remote private
addresses, unspecified and multicast addresses are refused. Authenticated calls created before the cutoff
are sent to the original bridge, preserving its in-memory state and capabilities.
Calls created at/after the cutoff use the candidate. Old bridge errors never
fall back to a new session or claim registration.

A safe activation must start the candidate before a sufficiently future cutoff,
finish the private CloudFront-origin switch before that cutoff, and keep the
predecessor running until cutoff plus the configured absolute call lifetime.
If origin propagation cannot finish before cutoff, keep the original route and
choose a new candidate cutoff; do not split one call between generations.
The predecessor's origin, credentials, TTL and call-validation settings must
match. Keep the old container until all pre-cutover calls have expired. No raw
capabilities or audio need to be exported or persisted for this design.

Voice routing configuration is disabled by default. Its settings alone are not
proof of a deployed handover. Existing email/Telegram sessions still need a
controlled transition; copied source files are not evidence of active code.
The Telegram fallback origin must also target a source-aware backend before
activation, not a retained pre-source API generation.

Telegram's remaining message/callback/speech/polling exception boundaries now log
only the error class and return localized service text. Raw upstream exceptions
are not sent back to the citizen. The sample/default fallback no longer points
to a retained older API. Existing deployed environment overrides must still be
reviewed during handover; changing a default does not rewrite a running service.

## Concurrent public-read finding

A bounded two-minute workload with four concurrent requests made 440 public
reads. Citizen and officer pages had no failures; 33 of 146 catalog reads returned
429 under the current shared request quota. This is recorded as a limitation,
not a successful load gate. A separate bounded quota for the three exact
reference-data GET routes is implemented and locally tested; intake operations
retain their existing protection. The change is now deployed as API 00adf4f. A matched four-concurrent, two-minute
rerun made 424 requests with zero failures, including all 141 catalog reads;
see [public read verification](PUBLIC_READ_VERIFICATION.md).

## Deployed voice handover — b19dba9

A separate private CloudFront VPC origin targets the new bridge on host port 8008.
Ingress is limited to the AWS-managed CloudFront VPC origin security group. The
new bridge forwards calls created before the recorded cutoff to the original
host-local bridge on port 8002. CloudFront deployment completed before the cutoff.
Both bridges remain running, and the predecessor is retained through cutoff plus
the configured 30-minute absolute call lifetime. Renaming containers changed no
listening process or active-call state.

Authenticated synthetic webhook envelopes through the actual public route verified
that a pre-cutover call could end on its original bridge. A post-cutover call
started a real-model intake draft in 4.164 seconds, classified C003, and stored
exactly one VOICE/NEEDS_INFO draft. Repeating the tool request returned the same
result; the response exposed no stream or receipt token. The synthetic call then
ended. Nothing was confirmed or filed. This is webhook/API integration evidence,
not a real phone/audio session or an outbound call.

Voice candidate uses the existing credential and assistant scope, the current
HTTPS backend, and a 50-second backend timeout within the CloudFront read timeout.
Both bridge processes were running with zero restarts at verification. The
canonical `nivaran-vapi-adapter` now names the new bridge; the old bridge has a
`nivaran-vapi-legacy-` name. Email and Telegram processes remain unchanged.


## Reply destination

Email replies go to the verified incoming sender, with In-Reply-To/References
preserving the incoming conversation. Incoming Reply-To does not redirect the
outgoing citizen response. Telegram replies stay in the originating chat/session.
There is no fixed test recipient or separate citizen destination. Two interleaved
sender/session isolation regressions were added; all 58 email/Telegram tests pass.
Fixture checks do not establish that the older polling processes have activated
the prepared source updates. Live channel verification can observe a sender's
normal incoming test conversation without configuring a dedicated recipient.
