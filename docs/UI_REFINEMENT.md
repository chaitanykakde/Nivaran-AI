# Citizen and officer interface refinement

Local branch: `phase6uichanges`. This is a UI change across the citizen portal, officer consoles and public activity views. Existing intake, authentication, policy, privacy, routing, telemetry and submission API contracts remain in place. No deployment or push is part of this change.

## What changed

- Citizen reporting uses a conventional form with a bordered textarea, a stable microphone icon and label, a clear Continue action, separate privacy controls and review/receipt progress. The composer stays in document flow so it cannot float over other controls. Collapsed-navigation and narrow-screen layouts are covered by browser tests.
- The workspace top bar groups municipal identity, current page, language and account controls. Filing navigation no longer also appears active on the sign-in page.
- The landing page has a more deliberate type/spacing hierarchy, restrained interaction feedback and locally generated before/after illustrations. Images remain visible on mobile and are delivered through responsive WebP variants. Comparison sliders preserve pointer and keyboard operation, lazy loading and an explicit image-error state.
- Sign-in/sign-up retain entered information while switching modes, include a show/hide password control and use brief state transitions. No new authentication endpoints or storage schemes were added.
- Tracking emphasizes the current status and next action, keeps the displayed case visible during refresh, looks up human-readable department names through the existing reference endpoint, exposes a copy-ID control and groups deadlines, timeline, evidence and feedback. Private receipt handling and resolution feedback remain capability-checked by the existing backend. Refresh always reloads the displayed case with its loaded receipt.
- Shared product tokens unify neutral surfaces, borders, typography, focus treatment and motion. Officer/admin screens keep their existing role-specific controls, tables and data. Mobile console navigation now uses a native dialog for focus containment and Escape dismissal.
- The architecture/activity page gives more room to the diagram and aligns it with the decision log. Nodes have enough height for their labels, an explicit state legend and working stage buttons. Read-only diagram wrappers previously prevented pointer interaction with embedded buttons; those buttons now explicitly accept pointer events and opt out of node dragging/panning. The diagram also stays mounted while the case snapshot loads, preventing an intermittent blank canvas during the architecture-to-case transition. Selecting a stage explains the filter and updates the log; Clear filter restores the complete view. Optional approval paths remain visibly connected as possible routes without implying recorded activity.
- Public logs and cost/system telemetry use the same restrained controls and focus treatment. Grievance Activity includes a staged top-to-bottom graph reveal, staggered event entries, two finite current-step highlight cycles, search-icon feedback, hover/focus treatment and disclosure transitions. Animation targets graph and list contents so measured layout stays stable. Live-flow indicators remain tied to recorded state. Reduced-motion preferences disable decorative motion.

## Shared sources

- `packages/ui/product.css`: shared surface, type colour, focus and motion tokens.
- `apps/web/src/portal.css`: landing, account forms and common citizen controls.
- `apps/web/src/intake.css`: reporting flow and its responsive controls.
- `apps/web/src/tracking.css`: case lookup, progress and feedback.
- `apps/admin/src/console.css`: officer/admin shells and shared UI states.
- `apps/admin/src/features/telemetry/telemetry.css`: architecture and event-log presentation.

## Local preview

```sh
cd apps/web
npm run dev
# http://127.0.0.1:5175
```

```sh
cd apps/admin
npm run dev -- --host 127.0.0.1
# http://127.0.0.1:5174
```

Useful routes: citizen `/`, `/report`, `/signin`, `/track`, `/cases`; officer `/accounts`, `/addressal/queue`, `/resolver/work-orders`, `/dashboard`, `/system-telemetry`; public `/public/telemetry` and `/public/ai-logs`.

A guest enters reporting through File anonymously. Account-only routes still require their existing session. Local API services must be available for real data; empty/error states are intentional when they are unavailable. Browser tests use synthetic fixtures, not production citizen records.

## Verification

Both application production builds pass. All 10 citizen API contract tests and 88 browser tests pass. Coverage includes anonymous and authenticated filing, draft recovery, location/photos, policy fields, private receipts, resolution confirmation/dispute, officer role navigation, notices, escalation, graph state/replay, stage filtering, reduced motion, password visibility and mobile focus containment.

```sh
cd apps/web
npm run build
npm test
CHROME_PATH='/Applications/Chrome.app/Contents/MacOS/Google Chrome' \
CITIZEN_TEST_URL=http://127.0.0.1:5175 \
ADMIN_TEST_URL=http://127.0.0.1:5174 \
node_modules/.bin/playwright test
```

```sh
cd apps/admin
npm run build
```

Rendered layouts were inspected at mobile and desktop sizes. Control tests include 320, 390, 768 and 1440 pixel widths with collapsed navigation. Graph/tracking screenshots were checked at 390 and 1440 pixels. No page errors or horizontal overflow were observed in the screenshot fixtures. This is local UI verification, not a production data or real-world resolution test. The admin build retains its existing large-chunk advisory; it does not fail the build.

## Generated illustration assets

The built-in image-generation tool was used, followed by the existing responsive image optimizer. Generated scenes are hypothetical and are labelled as AI-generated illustrations in the portal. They are not municipal completion evidence. Existing official imagery remains available in the municipal-information section.

| Source asset | Purpose |
| --- | --- |
| `apps/web/public/images/civic-before-after-overview.png` | Landing-page before/after overview |
| `apps/web/public/images/impact-water-v2.png` | Matching panoramic halves for the water comparison slider |

Responsive WebP derivatives are stored in `apps/web/public/images/optimized/` and registered in `apps/web/src/image-assets.json` by `scripts/optimize-images.mjs`. Project images are stored in the repository; the site does not depend on a temporary generated-image path or remote image host.

### Overview generation prompt

> Create a realistic editorial-style civic before-and-after comparison image for a Nanded, Maharashtra citizen grievance portal. Landscape 3:2 overall image with two equally wide panels directly beside each other, no gutter. BOTH panels show exactly the same ordinary small Indian residential street from the identical eye-level camera position, same modest cream and muted terracotta buildings, a neem tree, utility pole, distant parked bicycle, soft overcast daylight. Left half: one damaged roadside water pipe leaks clean water across a small rough patch of road, shallow puddle, no people. Right half: same pipe professionally repaired, the patch neatly reinstated, street dry and clean, all buildings/tree/bicycle remain identical. Calm believable municipal maintenance outcome, precise texture, restrained natural colours, no dramatic disaster, no luxury transformation. No writing, no labels, no logos, no watermark, no government seals. This is an illustrative hypothetical scene, not a record of a real completed project. Compose halves so each is a standalone matching wide street view, suitable for a before/after slider using halves of this one image.

### Panoramic edit prompt

The overview above was supplied as the edit target.

> Edit this hypothetical before-and-after illustration for a website comparison slider. Make the OUTPUT a very wide panoramic image with exact 3:1 overall aspect ratio (for example 3072 by 1024). Two equal side-by-side panels with NO gutter: each panel itself must be a landscape 3:2 frame, showing the same view. Extend the photographed scene outward to make each panel genuinely wide; preserve the existing water leak in the left foreground and repaired pipe/dry street in the right foreground, the same cream and terracotta buildings, neem tree, utility pole and bicycle, same camera and weather. Show enough foreground in both panels to clearly see the pipe and puddle/repair. Do not squeeze, stretch or vertically crop the scene. Photorealistic, ordinary Maharashtra neighbourhood; no people, writing, labels, seals, logos or watermark. This asset will be labelled as an AI-generated illustration in the interface.

## Scoped telemetry restoration

After the initial UI deployment, the public system workflow and the system telemetry/cost page were restored from main commit `2ce51b403c89aa61fbb433831cbce3a7451125e8` at the user’s request. Their page styles, workflow components and telemetry primitives now match that main version. The citizen portal and other officer dashboards retain the UI refinement above. Tests for the discarded graph styling and new stage-filter strip were removed; existing telemetry behavior tests remain.

Restoration validation: admin production build passed; all 15 existing telemetry browser tests passed. The restored cost page rendered at 390 and 1440 pixels with synthetic summary data, working time-range controls, no page errors and no horizontal overflow.
