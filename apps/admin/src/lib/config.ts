export const API_BASE: string =
  (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ??
  'https://dq8boqvd8dkmu.cloudfront.net'

export const LOCAL_DEMO = import.meta.env.DEV &&
  /^https?:\/\/(?:localhost|127\.0\.0\.1)(?::\d+)?$/.test(API_BASE) &&
  ['localhost', '127.0.0.1'].includes(window.location.hostname)

export const DEMO_OFFICER = {
  username: LOCAL_DEMO ? 'officer.d002' : '',
  password: LOCAL_DEMO ? 'nivaran_officer_dev_only' : '',
}

export const AUTO_LOGIN = LOCAL_DEMO && import.meta.env.VITE_AUTO_LOGIN === 'true'
