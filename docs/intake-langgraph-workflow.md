# Citizen intake workflow

## Implementation plan

1. Trace the web, streaming and MCP routes to the shared draft service. Keep the existing API and event contracts. Run a compiled LangGraph turn from that service using the existing DeepSeek adapter and its telemetry. Persist conversation and confirmed fields through the existing draft repository.
2. Give the model the scrubbed conversation, current draft, catalog and allowlisted tools. Let it interpret ambiguous and multilingual reports, ask questions, and propose typed updates. Limit model calls, tool batches and retries. Reject malformed tool calls and use the existing grounded fallback during provider failures.
3. Derive visible actions and the next step from the validated draft. Apply the same requirements to chat replies, GPS, manual editing, photo actions and explicit confirmation. Preserve supported emergency and human review paths.
4. Run regression tests for the original landmark-only report, complete initial reports, missing fields, uncatalogued and out-of-district issues, multilingual turns, unsafe model output, provider failure, location corrections, photo upload or skip and explicit confirmation. Build the React app and use the existing local tests for other channels and downstream handoff.

## Turn and citizen workflow

| Draft state | Agent behavior | Citizen action |
| --- | --- | --- |
| Greeting, vague issue or missing category | Clarify the civic issue in the citizen's language | Send more context |
| Status or resolution feedback | Use the authorized tracking flow | Open Track with the required access |
| Unsupported issue or known out-of-district location | Explain the applicable scope | Clarify jurisdiction or use the appropriate service |
| Issue known, taluka or exact spot missing | Ask for the missing detail and offer location tools | Type a named landmark or address, enter location manually, or share GPS from the site |
| Ambiguous location or conflicting answers | Preserve grounded details and clarify the conflicting field | Correct the location or explicitly request human review where eligible |
| Standard report with validated location | Offer optional photos | Upload up to three or skip |
| Sensitive or emergency report | Follow the existing protected or fast-track policy | Review when eligible |
| Ready for review | Show validated fields and any unresolved location review flag | Edit or explicitly confirm |
| Confirmed | Preserve the grievance receipt and existing downstream dispatch | Track the case |

The LangGraph turn runs model, tool, and finalization nodes. Tool results return to the model within a bounded loop. The draft repository remains the source of truth across requests and restarts. Citizen text and model output are inputs to validation. Only the authenticated or receipt-bound confirmation path can file a grievance.

## Verification and rollout

Use scripted providers for repeatable checks and a synthetic live provider smoke test when the configured API is reachable. Verify action payloads alongside reply text, stored draft state, confirmation and dispatch. Protect case content in test output. Run locally against existing code and fixtures without resetting data. Use measured results to judge readiness for deployment.

[LangGraph Graph API documentation](https://docs.langchain.com/oss/python/langgraph/graph-api)

## Local verification

- The local API replayed the same missing-taluka report in English, Marathi and Hindi using the configured DeepSeek model. All three showed location controls, offered photos after the taluka was supplied, reached review after photos were declined and filed only after explicit confirmation.
- The automated suite passed 616 tests. It covered the streaming contract, premature confirmation, ambiguous talukas, mismatched GPS, protected categories, unavailable providers and Marathi landmarks with attached proximity suffixes.
- The citizen portal passed its TypeScript check and production build. Twenty-one integration tests were skipped because their local database or live service prerequisites were unavailable. An isolated PostgreSQL attempt stopped at the missing pgvector extension. The real-model replay used an in-memory repository.
- Observed model-backed turns took about 10–30 seconds in the synthetic replay. Review and submit used the validated draft without additional model requests. Jurisdiction from GPS still relies on the existing approximate district bounds and taluka centroids.

## GPS address lookup

The location endpoint can use Amazon Location Places to suggest a nearby street
address for an explicitly shared GPS pin. Enable it with
`NIVARAN_REVERSE_GEOCODING=1` and grant the API role
`geo-places:ReverseGeocode` on the configured region's provider. The API asks
Amazon Location for storage-enabled results, keeps the original pin, and skips
the lookup for confidential cases, low-accuracy positions, and existing
citizen-entered addresses. A failed lookup preserves the pin. The citizen can
replace the suggestion in the review form.

[Amazon Location reverse geocoding](https://docs.aws.amazon.com/location/latest/developerguide/reverse-geocode.html)

Set `NIVARAN_NOMINATIM_URL` to a private or contracted Nominatim service to
try OpenStreetMap data first. The service may return the nearest mapped
feature. Intake checks proximity and requires a named street or civic
landmark before accepting a suggested address. The public OpenStreetMap
Foundation endpoint is for paced tests using public pins. See the
[Nominatim usage and privacy policy](https://operations.osmfoundation.org/policies/nominatim/).

### Shared staging host

The private staging geocoder uses a Nanded extract cropped from Geofabrik’s
Western Zone dataset. The `nivaran-nominatim` container joins the API's Docker
network without a published port. It imports in reverse-only mode with one
import thread and a separate `nivaran-nominatim-postgres` volume. The map volume
and the civic grievance database have independent lifecycles.

The staging API uses `NIVARAN_NOMINATIM_URL=http://nivaran-nominatim:8080`.
Check the geocoder from inside the API container before setting this URL on a
new deployment. Staging sets `NIVARAN_REVERSE_GEOCODING=1` and
`NIVARAN_AMAZON_LOCATION_FALLBACK=0` for Nominatim-only intake. The imported file is a snapshot and
requires a refresh to pick up future OpenStreetMap edits.

[Geofabrik Western Zone extract](https://download.geofabrik.de/asia/india/western-zone.html)

### Google address suggestions

Staging selects Google Geocoding v4 with `NIVARAN_GEOCODER=google`. The API
reads the encrypted service account from
`NIVARAN_GOOGLE_GEOCODING_SSM_PARAMETER` and uses the reverse-geocoding OAuth
scope. For local testing, use `NIVARAN_GOOGLE_GEOCODING_CREDENTIALS_FILE` with an
ignored, access-restricted file.

The address suggestion is shown with Google Maps attribution in the immediate
location response. The draft keeps the citizen’s shared pin and address details
they enter. The provider suggestion stays out of persisted draft data, audit
events, and grievance records. The private Nominatim service remains available
for rollback.

[Google Geocoding data policies](https://developers.google.com/maps/documentation/geocoding/policies)
