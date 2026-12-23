# Web (Next.js PWA)

Part 1 client for guest and logged-in grievance intake.

## Scope

- Guest and authenticated intake flows
- Client-side Deepgram speech-to-text
- Receipt download using `receipt_token`

## Audio rule

Raw microphone audio stays on the device. The PWA sends transcript and metadata to `services/api`. Do not upload, cache on the server, or persist raw Web audio.

## Tokens

The API returns `stream_token` and `receipt_token` once. The client may hold them in memory or secure storage for the session. The database stores only SHA-256 hashes.

Implementation lands in `src/` in a later pass.
