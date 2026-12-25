// Typed client for the Nivaran intake API.
//
// Security / privacy notes:
//  - The public intake endpoints need NO auth token (CORS is open).
//  - `stream_token` is returned ONLY by /start and is kept in memory by the
//    caller (ApiError never logs it; we pass it as a query param per contract).
//  - `receipt_token` is shown ONCE and is never persisted by this client.
//  - Intake still sends transcript TEXT. Voice clips go only to /api/speech/stt
//    for Deepgram transcription and are discarded; they are never stored.
//  - The Deepgram API key stays on the server.

import type {
  Category,
  CitizenAccount,
  CitizenGrievance,
  CitizenLoginResponse,
  CitizenSignupResponse,
  ConfirmResponse,
  DraftSessionResponse,
  FeedbackDecision,
  GrievancePublic,
  LanguageCode,
  StartSessionBody,
} from './types'

const API_BASE: string = (
  import.meta.env.VITE_API_BASE || 'https://dq8boqvd8dkmu.cloudfront.net'
).replace(/\/+$/, '')

// --- Citizen JWT (in-memory source of truth for request auth) -------------
// The AuthProvider owns persistence (localStorage). We keep a module-level
// copy so request() can attach `Authorization: Bearer` without threading the
// token through every call site. The token is never logged.
let citizenToken: string | null = null

export function setCitizenToken(token: string | null): void {
  citizenToken = token || null
}

export function getCitizenToken(): string | null {
  return citizenToken
}

export class ApiError extends Error {
  status: number
  retryAfterSeconds?: number
  body?: unknown

  constructor(
    message: string,
    status: number,
    opts?: { retryAfterSeconds?: number; body?: unknown },
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.retryAfterSeconds = opts?.retryAfterSeconds
    this.body = opts?.body
  }

  get isRateLimited() {
    return this.status === 429
  }

  get isJunkLimited() {
    return (
      this.status === 429 &&
      !!this.body &&
      typeof this.body === 'object' &&
      (this.body as { error?: string }).error === 'junk_limited'
    )
  }
}

function uuid(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  // Fallback for very old browsers.
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === 'x' ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

async function request<T>(
  path: string,
  init?: RequestInit,
  opts?: { auth?: 'required' | 'optional' },
): Promise<T> {
  // auth 'required' → citizen endpoints (always send the token; backend 401s if
  // missing/expired). auth 'optional' → public endpoints that LINK the result to
  // the account when a token is present (e.g. intake stamping); never blocks
  // anonymous use.
  const authHeader: Record<string, string> =
    opts?.auth && citizenToken ? { Authorization: `Bearer ${citizenToken}` } : {}
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
        ...authHeader,
        ...(init?.headers || {}),
      },
    })
  } catch (err) {
    throw new ApiError(
      `Network error — could not reach the service. ${
        err instanceof Error ? err.message : ''
      }`.trim(),
      0,
    )
  }

  if (res.status === 429) {
    let limitedBody: unknown = null
    const limitedText = await res.text()
    if (limitedText) {
      try {
        limitedBody = JSON.parse(limitedText)
      } catch {
        limitedBody = limitedText
      }
    }
    const junk =
      limitedBody &&
      typeof limitedBody === 'object' &&
      (limitedBody as { error?: string }).error === 'junk_limited'
    const detail =
      limitedBody && typeof limitedBody === 'object' && 'detail' in limitedBody
        ? String((limitedBody as { detail: unknown }).detail)
        : junk
          ? 'Your limit is exhausted. Please try after some time.'
          : 'Rate limited — please wait a moment and try again.'
    const retryAfter = res.headers.get('Retry-After')
    const seconds = retryAfter ? Number.parseInt(retryAfter, 10) : undefined
    throw new ApiError(detail, 429, {
      retryAfterSeconds: junk ? undefined : Number.isFinite(seconds) ? seconds : undefined,
      body: limitedBody,
    })
  }

  let data: unknown = null
  const text = await res.text()
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = text
    }
  }

  if (!res.ok) {
    const detail =
      data && typeof data === 'object' && 'detail' in data
        ? String((data as { detail: unknown }).detail)
        : `Request failed (${res.status}).`
    throw new ApiError(detail, res.status, { body: data })
  }

  return data as T
}

export const api = {
  base: API_BASE,
  uuid,

  /** Start a new intake session from the first transcript / text. */
  startSession(params: {
    text: string
    language_code: LanguageCode
    privacy_requested?: boolean
  }): Promise<DraftSessionResponse> {
    const body: StartSessionBody = {
      channel: 'WEB',
      message_id: uuid(),
      text: params.text,
      language_code: params.language_code,
      ...(params.privacy_requested ? { privacy_requested: true } : {}),
    }
    return request<DraftSessionResponse>(
      '/api/intake/session/start',
      {
        method: 'POST',
        body: JSON.stringify(body),
      },
      // Optional: when a citizen is logged in, stamp the draft so the resulting
      // grievance links to their account. Anonymous intake is unaffected.
      { auth: 'optional' },
    )
  },

  /** Reply to an open session (answer a clarifying question / fill a slot). */
  replySession(params: {
    draft_id: string
    stream_token: string
    text: string
  }): Promise<DraftSessionResponse> {
    const qs = new URLSearchParams({ stream_token: params.stream_token })
    return request<DraftSessionResponse>(
      `/api/intake/session/${encodeURIComponent(params.draft_id)}/reply?${qs}`,
      {
        method: 'POST',
        body: JSON.stringify({ message_id: uuid(), text: params.text }),
      },
    )
  },

  /** Confirm and submit the reviewed draft. Returns the receipt_token ONCE. */
  confirmSession(params: {
    draft_id: string
    stream_token: string
  }): Promise<ConfirmResponse> {
    const qs = new URLSearchParams({ stream_token: params.stream_token })
    return request<ConfirmResponse>(
      `/api/intake/session/${encodeURIComponent(params.draft_id)}/confirm?${qs}`,
      { method: 'POST' },
    )
  },

  /** Public status lookup (no auth). */
  getGrievance(grievanceId: string): Promise<GrievancePublic> {
    return request<GrievancePublic>(
      `/api/grievances/${encodeURIComponent(grievanceId)}`,
    )
  },

  /** Citizen confirm/dispute feedback using their receipt_token. */
  sendFeedback(params: {
    grievance_id: string
    decision: FeedbackDecision
    receipt_token: string
    note?: string
  }): Promise<unknown> {
    return request(
      `/api/grievances/${encodeURIComponent(
        params.grievance_id,
      )}/feedback`,
      {
        method: 'POST',
        body: JSON.stringify({
          decision: params.decision,
          receipt_token: params.receipt_token,
          ...(params.note ? { note: params.note } : {}),
        }),
      },
    )
  },

  // --- Citizen authentication (/api/citizen) ------------------------------

  /** Create an account. Returns the profile — the client logs in afterwards. */
  signup(body: { email: string; password: string }): Promise<CitizenSignupResponse> {
    return request<CitizenSignupResponse>('/api/citizen/signup', {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  /** Log in. Returns the citizen JWT in `token`. */
  login(body: { email: string; password: string }): Promise<CitizenLoginResponse> {
    return request<CitizenLoginResponse>('/api/citizen/login', {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  /** Stateless logout — the client simply discards the token. */
  logout(): Promise<unknown> {
    return request('/api/citizen/logout', { method: 'POST' }, { auth: 'required' })
  },

  /** Always 200 — never reveals whether the email is registered. */
  requestPasswordReset(email: string): Promise<unknown> {
    return request('/api/citizen/password-reset/request', {
      method: 'POST',
      body: JSON.stringify({ email }),
    })
  },

  confirmPasswordReset(token: string, newPassword: string): Promise<unknown> {
    return request('/api/citizen/password-reset/confirm', {
      method: 'POST',
      body: JSON.stringify({ token, new_password: newPassword }),
    })
  },

  /** Current account profile (requires a valid citizen token). */
  me(): Promise<CitizenAccount> {
    return request<CitizenAccount>('/api/citizen/me', undefined, { auth: 'required' })
  },

  /** The caller's own grievances. */
  myGrievances(): Promise<CitizenGrievance[]> {
    return request<{ grievances: CitizenGrievance[] }>(
      '/api/citizen/grievances',
      undefined,
      { auth: 'required' },
    ).then((r) => r.grievances ?? [])
  },

  /** Link a past anonymous grievance to the account via its receipt_token. */
  claimGrievance(grievanceId: string, receiptToken: string): Promise<unknown> {
    return request(
      `/api/citizen/grievances/${encodeURIComponent(grievanceId)}/claim`,
      {
        method: 'POST',
        body: JSON.stringify({ receipt_token: receiptToken }),
      },
      { auth: 'required' },
    )
  },

  getTalukas(): Promise<string[]> {
    return request<{ talukas: string[] }>('/api/reference/talukas').then(
      (r) => r.talukas ?? [],
    )
  },

  getCategories(): Promise<Category[]> {
    return request<{ categories: Category[] }>('/api/reference/categories').then(
      (r) => r.categories ?? [],
    )
  },

  async transcribe(blob: Blob): Promise<{ transcript: string; language: LanguageCode }> {
    let res: Response
    try {
      res = await fetch(`${API_BASE}/api/speech/stt`, {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'Content-Type': blob.type || 'audio/webm',
        },
        body: blob,
      })
    } catch (err) {
      throw new ApiError(
        `Network error — could not reach the service. ${
          err instanceof Error ? err.message : ''
        }`.trim(),
        0,
      )
    }
    const data = await res.json().catch(() => null)
    if (!res.ok) {
      const detail =
        data && typeof data === 'object' && 'detail' in data
          ? String((data as { detail: unknown }).detail)
          : `Request failed (${res.status}).`
      throw new ApiError(detail, res.status, { body: data })
    }
    const transcript = String((data as { transcript?: string })?.transcript || '').trim()
    const language = (data as { language?: LanguageCode })?.language
    return {
      transcript,
      language: language === 'hi' || language === 'mr' || language === 'en' ? language : 'en',
    }
  },

  async synthesize(text: string, language: LanguageCode): Promise<Blob> {
    let res: Response
    try {
      res = await fetch(`${API_BASE}/api/speech/tts`, {
        method: 'POST',
        headers: {
          Accept: 'audio/mpeg',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ text, language }),
      })
    } catch (err) {
      throw new ApiError(
        `Network error — could not reach the service. ${
          err instanceof Error ? err.message : ''
        }`.trim(),
        0,
      )
    }
    if (!res.ok) {
      throw new ApiError(`Speech playback failed (${res.status}).`, res.status)
    }
    return res.blob()
  },
}
