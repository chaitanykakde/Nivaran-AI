export const API_BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ??
  (import.meta.env.DEV && ['localhost', '127.0.0.1'].includes(window.location.hostname)
    ? 'http://127.0.0.1:8000'
    : 'https://dq8boqvd8dkmu.cloudfront.net')

export const LOCAL_DEMO = import.meta.env.DEV &&
  /^https?:\/\/(?:localhost|127\.0\.0\.1)(?::\d+)?$/.test(API_BASE) &&
  ['localhost', '127.0.0.1'].includes(window.location.hostname)

export const DEMO_OFFICER = {
  username: LOCAL_DEMO ? 'officer.d002' : '',
  password: LOCAL_DEMO ? 'nivaran_officer_dev_only' : '',
}

/** Testing only: fills the password for the chosen account. Empty turns it off. */
export const DEMO_PASSWORD: string =
  (import.meta.env.VITE_DEMO_OFFICER_PASS as string | undefined) ?? DEMO_OFFICER.password

export const EPHEMERAL_OFFICER_SESSION = import.meta.env.VITE_OFFICER_EPHEMERAL_SESSION === 'true'

export function demoPasswordFor(username: string): string {
  if (/^officer\.d(?:00[1-9]|01[0-9]|020)$/.test(username)) return DEMO_PASSWORD
  if (username === 'resolver') return import.meta.env.VITE_DEMO_ADDRESSAL_PASS ?? DEMO_OFFICER.password
  if (LOCAL_DEMO && ['superadmin', 'superadmin_readonly'].includes(username)) return DEMO_OFFICER.password
  return ''
}

export const AUTO_LOGIN = LOCAL_DEMO && import.meta.env.VITE_AUTO_LOGIN === 'true'
