# Apps

Client-side surfaces only. Backend, agents, and adapters live under `services/`.

- `mobile/` — Flutter citizen intake (CloudFront `/` and Android)
- `officer-web/` / officer Flutter at CloudFront `/officer-app/`
- `admin/` — officer React console on the admin CloudFront distribution

Clients perform STT locally or via Deepgram and send transcript plus metadata. Raw Web/App audio is never uploaded for storage.
