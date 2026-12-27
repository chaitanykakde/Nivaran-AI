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

Browser tests use intercepted API fixtures; they never create production grievances or send real email. The production website calls the existing same-origin `/api/*` endpoints. Local previews require fixtures or a configured development reverse proxy for API traffic.

## Features

Localized landing content and five lazy image comparisons; login/signup/password reset; anonymous and confidential reporting; text-first intake; optional browser dictation into editable text; GPS and multiple photos; review/correction and explicit confirmation; downloadable receipts; account history/claiming; public/private tracking, department proof and confirm/dispute responses; email verification links.

No speech synthesis, automatic microphone use, audio upload, or new speech provider. Dictation availability depends on the browser, its speech service and microphone permissions. Typed chat always remains available.

Drafts stay in memory across client navigation. Account and receipt capabilities use session storage when available. Protected photo requests send authorization in headers; image URLs are restricted to the trusted API origin. Tokens never enter public status URLs.

## Deployment

`scripts/deploy_frontend.sh web` builds this React app. `scripts/deploy_frontend.py web BUCKET DISTRIBUTION --retire-flutter` publishes hashed assets before the entry page, preserves other hosted applications and APKs, retires only known Flutter website objects, and invalidates the citizen CDN. A retirement worker and startup cleanup remove only old Flutter caches. API/MCP routing and Flutter application source remain unchanged.

Images and source attribution: `docs/LANDING_IMAGE_SOURCES.md`.
