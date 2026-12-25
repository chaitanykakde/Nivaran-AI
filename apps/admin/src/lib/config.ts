// ---------------------------------------------------------------------------
// Runtime configuration (env-driven).
//
// VITE_API_BASE          — base URL of the live Nivaran backend.
// VITE_DEMO_OFFICER_USER — demo officer username used for auto-login.
// VITE_DEMO_OFFICER_PASS — demo officer password used for auto-login.
//
// NOTE: the demo officer credential below is a seed/dev account that only
// exists to make this public test URL browsable WITHOUT a manual login. It is
// acceptable to embed for this test deployment. For a real production console
// the login should go through a server-side proxy that injects the officer
// bearer token, so no credential ever ships in the browser bundle.
// ---------------------------------------------------------------------------

export const API_BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ??
  'https://dq8boqvd8dkmu.cloudfront.net'

export const DEMO_OFFICER = {
  username: (import.meta.env.VITE_DEMO_OFFICER_USER as string | undefined) ?? 'officer.d002',
  password: (import.meta.env.VITE_DEMO_OFFICER_PASS as string | undefined) ?? 'nivaran_officer_dev_only',
}

/** When true (default), the app auto-authenticates with DEMO_OFFICER on load. */
export const AUTO_LOGIN: boolean =
  (import.meta.env.VITE_AUTO_LOGIN as string | undefined) !== 'false'
