# WhatsApp adapter (parked)

**Status: forward-compatible hook for Part 2+. Not required for Part 1 builds.**

This folder reserves the channel adapter and webhook contract so later WhatsApp intake can plug in without reshaping `apps/`, `services/api`, or `packages/contracts`.

## Part 1 stance

- `WHATSAPP_ENABLED=false` by default
- CI for Part 1 must pass with this adapter absent or disabled
- Web and App remain the only intake channels in Part 1
- Server-side STT for WhatsApp audio is deferred (`WHATSAPP_SERVER_STT_ENABLED=false`)

## Later work

- Webhook verification and inbound message contract (`contracts/`)
- Mapping WhatsApp turns onto the same intake API used by Web/App
- Optional server STT, only after an explicit later-phase decision

Do not block API, worker, or client scaffolding on this adapter.
