# Citizen landing and intake review

The landing page now uses a neutral surface and one green accent. Signing in is
its primary action; anonymous reporting and tracking remain available. The report
journey uses a simple row/list rather than five large cards. Longer citizen,
illustration and city information stays available in expandable sections.

The intake page keeps the message box visible on the first 900px-high mobile
screen. Optional examples are expandable and still prefill the message; the
confidential example still selects identity protection. The page title, prompt,
help action and privacy setting have distinct sizes and spacing. Privacy copy no
longer exposes the internal term “masked relay”. Privacy enforcement is unchanged.
The composer uses a flat border and matching controls. Footer links now have space
between them. Desktop retains the municipal image without its gradient overlay;
mobile prioritizes reporting controls.

Verification covers English, Hindi and Marathi at 390px and 1440px, keyboard
activation of examples, private-example selection, focus, composer visibility,
and horizontal overflow. Existing browser workflows cover filing, correction,
photos, location, voice, receipt recovery, account access and policy fields.
Image tests now open the relevant section before exercising lazy loading and
responsive WebP rendering. This changes the interaction, not the image contract.

Local before/after images are in ignored `.local/citizen-hierarchy/`. Browser
checks use fixtures and do not file actual complaints or call an AI provider.
A production build and deployment do not establish wider AI accuracy or
operational launch approval. See [remaining work](REMAINING_TASKS.md).

Verification result: **57 browser checks passed**, **10 API contract checks
passed**, and the production TypeScript/Vite build passed. The first browser run
identified two tests that still expected hidden image sections to be open; both
were updated to exercise the new disclosure interaction, then the entire suite
passed. No backend or agent implementation changed in this UI release.

The release was published to the existing citizen CloudFront distribution with
hashed assets uploaded before the entry page and previous assets retained. The
invalidation completed. Direct CloudFront browser checks passed in all six
language/viewport combinations; twelve cloud screenshots were captured. These
checks exercised the landing page, guest intake, first-screen composer and private
example without sending a chat turn. Backend health returned HTTP 200. This is
separate from the fixture-based filing and officer integration suite.
