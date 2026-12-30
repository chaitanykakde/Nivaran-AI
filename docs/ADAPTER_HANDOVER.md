# Adapter handover preparation

This code is tested preparation. It does not claim that the existing email,
Telegram or voice processes have already changed generation.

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
retain their existing protection. Deploying that backend change and repeating the
workload remain necessary before claiming this limitation resolved on cloud.
