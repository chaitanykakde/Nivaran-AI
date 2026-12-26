# ADR 0001: Part 1 is Web/App-first

- Status: accepted
- Date: 2026-12-23

## Context

Nivaran AI needs a first intake path that can run cheaply, keep audio off the server, and still leave room for WhatsApp later.

## Decision

Part 1 ships Web and App intake only:

- `apps/mobile` Flutter citizen intake (web + Android)
- React officer and admin console in `apps/admin`
- client-side speech-to-text
- FastAPI + LangGraph intake on the backend

`services/adapters/whatsapp/` exists as a parked contract hook. Part 1 builds and CI must pass without it.

## Consequences

- No server-side STT in Part 1.
- WhatsApp webhooks and media download wait for a later phase.
- Shared contracts must stay channel-neutral so WhatsApp can reuse them later.
