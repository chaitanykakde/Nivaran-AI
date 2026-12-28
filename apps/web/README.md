# Nanded citizen website (React)

Production browser client in the existing `apps/web` scaffold. The Flutter mobile applications are maintained separately and are not modified by this website.

## Run and verify

```sh
npm ci
npm run dev
npm test
npm run build
npm run preview
CHROME_PATH="/path/to/chrome" npx playwright test
```

Browser tests use intercepted API fixtures; they never create production grievances or send real email. The production website calls the existing same-origin `/api/*` endpoints. Vite development and preview proxy API calls to `http://127.0.0.1:8000` by default. Set `NIVARAN_LOCAL_API` to use a different local FastAPI address.

## Features

Localized landing content and five lazy image comparisons; login/signup/password reset; anonymous and confidential reporting; text-first intake; optional multilingual Deepgram or browser dictation into editable text; GPS and multiple photos; review/correction and explicit confirmation; downloadable receipts; account history/claiming; public/private tracking, private citizen photos, department proof, officer messages, and confirm/dispute responses; email verification links.

The chat displays location and photo controls when the intake API emits `REQUEST_LOCATION` and `REQUEST_IMAGES`. The API also decides when the draft is ready for review.

Dictation starts after the citizen presses the microphone button. When Deepgram is available, React streams supported browser recordings to `/api/speech/stt/live` and shows interim text. Stop completes the transcript. The app can retry the recording through `/api/speech/stt` if live streaming fails, or use browser dictation when backend STT is unavailable. Citizens review the editable text before sending. The speaker button on an assistant reply plays audio from `/api/speech/tts`. Enable Deepgram in the local API and grant the browser microphone permission to test both paths.

Drafts stay in memory while the report is open. Account and receipt capabilities use session storage when available. Protected photo requests send authorization in headers; image URLs are restricted to the trusted API origin. Tokens never enter public status URLs.

## Deployment

`scripts/deploy_frontend.sh web` builds this React app. `scripts/deploy_frontend.py web BUCKET DISTRIBUTION --retire-flutter` publishes hashed assets before the entry page, preserves other hosted applications and APKs, retires only known Flutter website objects, and invalidates the citizen CDN. A retirement worker and startup cleanup remove only old Flutter caches. API/MCP routing and Flutter application source remain unchanged.

Images and source attribution: `docs/LANDING_IMAGE_SOURCES.md`.
