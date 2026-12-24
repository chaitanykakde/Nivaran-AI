// Typed client for the Nivaran intake API.
//
// Security / privacy notes:
//  - The public intake endpoints need NO auth token (CORS is open).
//  - `stream_token` is returned ONLY by /start and is kept in memory by the
//    caller (ApiError never logs it; we pass it as a query param per contract).
//  - `receipt_token` is shown ONCE and is never persisted by this client.
//  - Only transcript TEXT is ever sent — raw audio never leaves the device.

import type {
  Category,
  ConfirmResponse,
  DraftSessionResponse,
  FeedbackDecision,
  GrievancePublic,
  LanguageCode,
  StartSessionBody,
} from './types'

const API_BASE: string = (
  import.meta.env.VITE_API_BASE || 'http://43.205.217.182:8000'
).replace(/\/+$/, '')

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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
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
    const retryAfter = res.headers.get('Retry-After')
    const seconds = retryAfter ? Number.parseInt(retryAfter, 10) : undefined
    throw new ApiError('Rate limited — please wait a moment and try again.', 429, {
      retryAfterSeconds: Number.isFinite(seconds) ? seconds : undefined,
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
    return request<DraftSessionResponse>('/api/intake/session/start', {
      method: 'POST',
      body: JSON.stringify(body),
    })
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
      )}/feedback?is_authenticated=false`,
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
}
