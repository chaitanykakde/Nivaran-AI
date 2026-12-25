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
