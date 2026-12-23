# Mobile (Flutter)

Part 1 client for offline-friendly grievance intake.

## Scope

- Offline-friendly metadata capture
- Camera and GPS attachments (non-audio)
- Device STT or Deepgram STT on the client

## Audio rule

Raw microphone audio stays on the device. The app sends transcript and metadata to `services/api`. Do not upload or persist raw App audio.

## Tokens

`stream_token` and `receipt_token` are issued once by the API. Persist only what the session needs on device. Server-side storage is SHA-256 hashes only.

Implementation lands in `lib/` in a later pass.
