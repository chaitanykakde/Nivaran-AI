# Part 1 architecture overview

Part 1 lets a citizen file a grievance from the Web PWA or Flutter app. The backend accepts transcript and metadata, runs a short clarification loop, and later hands the confirmed grievance to async workers.

## Channels

| Channel | Part 1 role |
| --- | --- |
| `apps/web` | Primary PWA: guest and logged-in intake, client Deepgram STT, receipt download |
| `apps/mobile` | Flutter: offline-friendly metadata, camera/GPS, device or Deepgram STT |
| `services/adapters/whatsapp` | Parked. Not required to build or run Part 1 |

## Runtime pieces

```
[ Web PWA / Flutter ]
        |  transcript + metadata
        |  (no raw audio)
        v
[ services/api  FastAPI ]
        |  start / reply / edit / confirm / status / feedback
        v
[ services/intake-agent  LangGraph ]
        |  2-3 clarification rounds
        |  Postgres checkpointer
        v
[ Postgres 16 + pgvector ]
        |
        |  grievance confirmed
        v
[ SQS grievance-submitted ] ---> [ services/workers ]
        |
        +--> DLQ grievance-dlq after 3 failed receives
```

Local Compose runs Postgres, the API placeholder, and the worker placeholder. AWS bootstrap currently provides only the media bucket and the two queues.

## Data rules

- Clients send transcript text, not raw microphone audio.
- Optional non-audio media may later land in the S3 media bucket under prefixes such as `drafts/`.
- `drafts/` objects expire after 1 day.
- `stream_token` and `receipt_token` are stored as SHA-256 hashes.

## Shared contracts

`packages/contracts` is the source of truth for:

- category codes `C001`–`C030`
- department codes `D001`–`D020`
- `status`
- `privacy_mode`

Clients, API, workers, and the parked WhatsApp adapter should all consume those contracts.

## Out of scope for the current bootstrap

- NAT Gateway
- RDS / managed Postgres in AWS
- ECS or EC2
- KMS vault key (`part1_core` module, later)
- WhatsApp webhooks and server-side STT
