# Citizen React website and consistent dashboard theme

The citizen website at `https://dq8boqvd8dkmu.cloudfront.net/` now uses `apps/web` (React + Vite). The previous Flutter website is retired. Flutter mobile/native applications and backend/MCP logic are unchanged.

The existing dashboard at `https://d397u3xd8kh7nq.cloudfront.net/` retains its role workflows and feature configuration. Its login, public transparency, addressal and department surfaces now use the existing Flutter palette: green `#236354`, dark green `#133D34`, cream `#F7F5EE`, light green `#E5F0E8`. Status warning/error colors retain their meaning. Both sites use system typography, avoiding external font downloads.

The citizen flow is landing → sign-in/signup or anonymous entry → text chat → location/photos → review/correction → explicit submit → receipt → tracking and resolution feedback. Optional browser dictation only fills editable text; the website never speaks or automatically activates the microphone. Speech availability depends on the browser. Account-linked email verification and history use the existing API.

Run `npm ci`, `npm test`, `npm run build` in `apps/web`. `npm run test:e2e` covers citizen and dashboard browser fixtures; start production previews on ports 4175 and 4176 first. Set `CHROME_PATH`, `CITIZEN_TEST_URL` and `ADMIN_TEST_URL` as needed. Browser fixtures intercept API calls and do not create real grievances or send real email.

The publisher backs up old entry files locally, uploads hashed assets before index.html, retires allowlisted Flutter website files and invalidates the CDN. It preserves APKs and other hosted applications. The `flutter_service_worker.js` URL remains as a retirement worker to unregister old Flutter workers and clear only Flutter-named caches for returning website visitors. The React client also clears those legacy caches. API/MCP origin and route configuration is unchanged.
