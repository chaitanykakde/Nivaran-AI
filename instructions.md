# Instructions for agents working on Nivaran AI

Follow `CLAUDE.md` as well. This file records the location and Google Maps practices that citizen clients must share.

## Citizen clients

- Production browser intake is the React app in `apps/web`.
- The Flutter app in `apps/mobile` is the native citizen client. Its location flow must match the website.
- Both clients call the same intake API. Do not add a second geocoder in either client.

## Google Maps location

Google Geocoding runs only on the server, in `services/api/domain/google_geocoding.py`.

- Enable it with `NIVARAN_GEOCODER=google`.
- Credentials stay on the server: `NIVARAN_GOOGLE_GEOCODING_CREDENTIALS_FILE` or `NIVARAN_GOOGLE_GEOCODING_SSM_PARAMETER`.
- Never put a Google Maps key, service-account file, or geocoding call in `apps/web` or `apps/mobile`.
- The client sends the device pin to `POST /api/intake/session/{draft_id}/location` with `latitude`, `longitude`, and `accuracy_meters`.
- The API may return `google_address_suggestion`. That string is display-only. Do not save it in the draft card, device storage, logs, or analytics.
- A suggestion is offered only for an eligible report: Google mode, accuracy within 100 metres, a street address in India, and a report that is not sensitive, identity-hiding, or `MASKED_RELAY`.
- Protected reports are not sent to Google.
- If the citizen accepts the suggestion, send `PATCH /api/intake/session/{draft_id}/edit` with `broad_location_taluka`, `confirm_suggested_location: true`, and `nearby_landmark`. Do not send the Google address text back as `address`.
- If the citizen edits the suggestion or types a place, send `address` and `nearby_landmark` instead of `confirm_suggested_location`.
- Changing the taluka away from the GPS taluka drops the pin. Ask the citizen to share location again or enter the address.
- Manual entry uses `GET /api/reference/talukas` for the taluka list. If that list is unavailable, a typed taluka is still allowed and the API validates it.
- `POST /api/intake/session/{draft_id}/location-review` is only for a citizen who knows the taluka and does not know the exact spot. It does not file the grievance.
- Show Google Maps attribution whenever a suggestion is displayed. Tell the citizen to use GPS only when they are at the problem location.
- Resume may look the suggestion up again from the saved pin. The earlier suggestion text is not stored, so clients must not cache it.

## Citizen chat stream

The website sends each chat turn to `POST /api/intake/chat/stream` and shows progress and reply text as the stream events arrive. The Flutter app must use that same stream. Do not wait for the finished `/session/start` or `/reply` payload before showing the reply. Start speaking as soon as the first finished sentence arrives, and continue with the later ones.

Deepgram is the first voice on the website and the Telegram bot: `flux-anjali-hi` for Hindi, `flux-sneha-mr` for Marathi, and `flux-priya-en` for English. In the Flutter app, Hindi starts on the phone's own woman voice so it speaks at once, with Deepgram as its backup; Marathi and English start on Deepgram. For those two, the app requests each sentence separately from `POST /api/speech/tts` and fetches the next ones while one plays, because a whole reply in one clip starts much later. The phone's woman voice is only the fallback when a clip fails or takes longer than 8 seconds. If the stream drops, fall back to `POST /api/intake/chat` with the same `message_id`.

The Telegram bot follows the same talking turn. It speaks the welcome, turns each voice note into text, sends that text through the intake stream, speaks the reply in Hindi, Marathi, or English, and then asks the citizen to talk again. Voice recordings are transcribed and discarded.

## Client behaviour to keep aligned

After a GPS share, if the taluka is known and the exact spot is still missing, open the location form. Prefill the Google suggestion when the API returns one. Keep Share current location, manual entry, and “I don’t know the exact location” available while that location step is open.

The review card shows a confirmed map suggestion with Google Maps attribution. A stored non-Google reverse-geocoded address is labelled as a map suggestion from the GPS pin.

## Tests

- Client tests use fixtures. They do not call Google or create live grievances.
- Server tests stub `suggest_address` and assert the suggestion is returned and is absent from the saved draft.
- Keep pytest and Flutter tests offline.
