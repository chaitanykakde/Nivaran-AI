# React website verification

The citizen website lives in `apps/web`; native Flutter source is unchanged. Dashboard appearance updates are scoped to `apps/admin` styles, typography and login colors.

Validation includes 9 API contract tests and 22 browser checks: responsive landing/entry at 320, 390 and 1440px; comparison controls and lazy loading; anonymous chat and optional dictation; GPS/photo actions; draft correction/retry/confirmation; receipts and resolution feedback; account signup/history/logout; invalid-ID handling; Flutter cache retirement; blank/cancelled corrections; password reset; email verification and case claiming; missing-page navigation; officer login/public logs and central/department/superadmin dashboard shells.

Workflow browser tests intercept API calls with synthetic data, so they do not create production grievances, alter real accounts or send email. Live deployment verification additionally checks the real static routes, build hashes, cache invalidations, retirement worker and existing read-only API availability.

Commands: `npm test`, `npm run build`, `npm run test:e2e` in `apps/web`. Preview both apps on ports 4175 and 4176 for local browser checks. For live frontend checks set `CITIZEN_TEST_URL` and `ADMIN_TEST_URL` to the existing deployments. The browser runner continues to intercept API requests even when testing the live frontend URLs.

Latest report refinements add mandatory citizen-confirmed taluka/exact-place collection, a structured editor limited to the grievance description and location fields, and per-field optional dictation. Priority, category and department have no editor controls or edit payload fields. Grievance tracking now includes a clearer lookup card, actual stage-completion counts, status-specific guidance and responsive evidence/feedback sections. Scrollbars are hidden visually without disabling scrolling.

The image prebuild generates content-hashed responsive WebP derivatives from preserved originals. The largest variants together are approximately 69% smaller than the original files (1,419 KB versus 4,615 KB); smaller mobile variants reduce requests further. Image comparisons remain lazy and the municipal emblem has small responsive versions.

The tracking timeline follows the native Flutter presentation: an ordered connected rail, distinct completed/current/pending markers, plain-language stage labels, recorded times, current-stage due date, and all server-returned stages expanded. It does not invent an inspection or claim work occurred when the backend has no such stage. The conversation header uses a neutral citizen-account label and does not expose the signed-in email.
