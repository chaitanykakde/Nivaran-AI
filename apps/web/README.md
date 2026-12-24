# Nivaran AI — Web (audio-first citizen intake)

A production-quality, **audio-first** citizen grievance intake SPA for **Nivaran AI**.
Citizens tap a mic, speak their complaint in **English / हिंदी / मराठी**, answer a short
AI-led clarification chat, review a clean draft card, and submit — then look up status
and give feedback with their receipt token.

> **Privacy by design:** only the recognized **transcript text** is ever sent to the API.
> Raw microphone audio is never recorded, buffered, or uploaded. The app uses the browser's
> built-in **Web Speech API** — no external STT service, no API keys.

## Stack

- **Vite + React 18 + TypeScript**
- **Tailwind CSS** (class-based dark mode, custom civic palette)
- Browser **Web Speech API** (`SpeechRecognition` / `webkitSpeechRecognition`)
- No server/backend — static SPA talking to the live Nivaran intake API.

## Quick start

```bash
cd apps/web
npm install
npm run dev        # http://localhost:5173
```

Build / preview:

```bash
npm run build      # tsc -b && vite build  -> dist/
npm run preview    # serve the production build
```

## Configuration

The backend base URL lives in **one place only** — the `VITE_API_BASE` env var
(consumed in `src/lib/api.ts`). It is never rendered in the UI.

```bash
cp .env.example .env
# .env
VITE_API_BASE=http://<your-api-host>:8000
```

If unset, it defaults to the live hackathon API. The public intake endpoints need
**no auth token** (CORS is open).

## How the core flows work

### Audio-first intake
The hero of the Report tab is a large mic button. Tapping it starts speech recognition
with a live "listening…" state and interim transcript (`aria-live`). On stop, the final
transcript fills the input so the citizen can review/edit, then it is sent to
`POST /api/intake/session/start`. A text box is always available as a secondary/fallback
path. Browsers without `SpeechRecognition` (Safari/Firefox) automatically fall back to
text with a visible note.

### Conversational clarification
Responses render as chat bubbles. When `status === "NEEDS_INFO"`, the agent's
`questions` appear as bubbles and the citizen answers by voice or text
(`POST /api/intake/session/{draft_id}/reply?stream_token=…`).

### Interactive slot-filling (taluka dropdown)
When `missing_required_fields` includes `broad_location_taluka`, an inline **taluka
dropdown** (options from `GET /api/reference/talukas`) renders in the chat. Selecting a
value sends it as a `/reply`. Because the rendered control is derived from the latest
`status` + `missing_required_fields`, the dropdown disappears automatically once the slot
is filled and the flow advances (verified: taluka reply → `AWAITING_CONFIRM`). This is the
general pattern for any interactive missing-field control.

### Review & confirm
On `status === "AWAITING_CONFIRM"` a clean draft card shows category, department, taluka,
urgency, privacy mode and scrubbed summary with a prominent **Confirm** button
(`POST /api/intake/session/{draft_id}/confirm?stream_token=…`). On success the
`grievance_id` and the **one-time** `receipt_token` are shown with a clear "save this" note.

### Status & feedback
The **Check status** tab looks up `GET /api/grievances/{id}` and offers Confirm/Dispute
feedback (`POST /api/grievances/{id}/feedback?is_authenticated=false`) using the citizen's
receipt token.

### Multilingual (en / hi / mr)
The language switcher (a) sets `SpeechRecognition.lang` to `en-IN` / `hi-IN` / `mr-IN`,
(b) sends the matching `language_code` so the API returns clarification questions in that
language, and (c) localizes all app UI strings via a small in-repo i18n dictionary.

### Instant input guard
Before any network call the client rejects empty, `<5` char, or greeting-only text
(e.g. `hi`, `hello`, `thanks`, `नमस्कार`, `नमस्ते`, `धन्यवाद`) and shows a friendly
inline "please describe your grievance" message in the selected language. The server still
enforces this authoritatively — this is purely for snappy UX.

## Security / privacy invariants honoured

- Only transcript **text** is sent; audio never leaves the device.
- `stream_token` is returned only by `/start` and kept **in memory** (React state) —
  never `localStorage`.
- `receipt_token` is shown once and never persisted by the client.
- `429` responses are handled gracefully with a cooldown that respects `Retry-After`.

## Project structure

```
apps/web/
├─ index.html
├─ vite.config.ts · tailwind.config.js · postcss.config.js
├─ tsconfig*.json
├─ .env.example
├─ public/favicon.svg
└─ src/
   ├─ main.tsx · App.tsx · index.css · vite-env.d.ts
   ├─ lib/
   │  ├─ api.ts        # typed API client (single source of API base URL)
   │  ├─ types.ts      # contract types + canonical enums
   │  ├─ speech.ts     # Web Speech API wrapper (transcript only)
   │  ├─ useSpeech.ts  # React hook around speech
   │  ├─ validate.ts   # client-side junk-input guard
   │  └─ format.ts     # enum/date/badge formatting
   ├─ i18n/
   │  ├─ strings.ts    # en / hi / mr dictionary
   │  └─ useI18n.tsx   # language provider + t()
   ├─ theme/useTheme.tsx   # light/dark provider
   └─ components/
      ├─ Header.tsx · MicButton.tsx · Composer.tsx
      ├─ ChatBubble.tsx · TalukaDropdown.tsx · DraftCard.tsx
      ├─ ReceiptPanel.tsx · CopyField.tsx · StatusView.tsx
      ├─ ReportView.tsx   # intake orchestrator / state machine
      └─ icons.tsx
```
