export type Card = {
  category_id?: string;
  category_label?: string;
  responsible_department_id?: string;
  broad_location_taluka?: string;
  broad_location_locality?: string;
  latitude?: number;
  longitude?: number;
  location_source?: string;
  address?: string;
  nearby_landmark?: string;
  urgency?: string;
  privacy_mode?: string;
  scrubbed_summary?: string;
  anon_relay_token?: string;
};
export type Attachment = {
  id?: string;
  attachment_id?: string;
  preview_path?: string;
  preview_url?: string;
  filename?: string;
};
export type Draft = {
  draft_id: string;
  stream_token?: string;
  status: string;
  citizen_message?: string;
  questions?: string[];
  intent?: string;
  ui_actions?: Array<{
    type?: string;
    action?: string;
    [key: string]: unknown;
  }>;
  missing_required_fields?: string[];
  draft_card: Card;
  attachments?: Attachment[];
};
export type CaseStage = {
  key: string;
  state: string;
  at?: string | null;
  detail?: string | null;
  due_at?: string | null;
};
export type CaseStatus = {
  grievance_id: string;
  status: string;
  category_label?: string;
  responsible_department_id?: string;
  scrubbed_summary?: string;
  current_stage?: string;
  stages?: CaseStage[];
  resolution_attachments?: Attachment[];
  attachments?: Attachment[];
  [key: string]: unknown;
};
export type Receipt = {
  grievance_id: string;
  receipt_token?: string;
  status: string;
  category_label?: string;
  responsible_department_id?: string;
  [key: string]: unknown;
};
export type Account = { token: string; email: string; expires_at?: string };
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}
export function caseId(raw: string) {
  const id = raw.trim().replace(/^#/, "").toUpperCase();
  if (!/^GRV-\d{4}-\d{6}$/.test(id))
    throw new Error("Enter a grievance ID such as GRV-2026-000123.");
  return id;
}
export class CitizenApi {
  constructor(
    public base = "",
    public token = "",
    private transport: typeof fetch = (...args) => fetch(...args),
  ) {}
  async request<T>(
    path: string,
    body?: unknown,
    options: {
      auth?: boolean;
      method?: string;
      query?: Record<string, string>;
    } = {},
  ): Promise<T> {
    const q = options.query ? `?${new URLSearchParams(options.query)}` : "";
    const headers = new Headers();
    if (options.auth && this.token)
      headers.set("Authorization", `Bearer ${this.token}`);
    if (body !== undefined && !(body instanceof FormData))
      headers.set("Content-Type", "application/json");
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 45000);
    try {
      const response = await this.transport(`${this.base}${path}${q}`, {
        method: options.method || (body !== undefined ? "POST" : "GET"),
        headers,
        body:
          body === undefined
            ? undefined
            : body instanceof FormData
              ? body
              : JSON.stringify(body),
        signal: controller.signal,
        cache: "no-store",
      });
      const json = await response.json().catch(() => null);
      if (!response.ok) {
        const detail = json?.detail;
        throw new ApiError(
          typeof detail === "string"
            ? detail
            : response.status === 429
              ? "Too many requests. Please wait a moment."
              : `Request failed (${response.status}). Please try again.`,
          response.status,
        );
      }
      if (json === null)
        throw new Error("The service returned an unexpected response.");
      return json as T;
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError")
        throw new Error("The request timed out. Please try again.");
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }
  async login(email: string, password: string, create = false) {
    if (create) await this.request("/api/citizen/signup", { email, password });
    const account = await this.request<Account>("/api/citizen/login", {
      email,
      password,
    });
    this.token = account.token;
    return account;
  }
  me() {
    return this.request<{ email: string; is_verified: boolean }>(
      "/api/citizen/me",
      undefined,
      { auth: true },
    );
  }
  cases() {
    return this.request<{ grievances: CaseStatus[] }>(
      "/api/citizen/grievances",
      undefined,
      { auth: true },
    );
  }
  start(text: string, language: string, anonymous: boolean, privacy: boolean) {
    return this.request<Draft>(
      "/api/intake/session/start",
      {
        channel: "WEB",
        message_id: crypto.randomUUID(),
        text,
        transcript_source: "client_stt",
        language_code: language,
        privacy_requested: privacy,
      },
      { auth: !anonymous },
    );
  }
  draft<T = Draft>(
    draft: Draft,
    action: string,
    body: unknown = {},
    method = "POST",
  ) {
    if (!draft.stream_token)
      throw new Error("Your draft session is unavailable. Start a new report.");
    return this.request<T>(
      `/api/intake/session/${encodeURIComponent(draft.draft_id)}/${action}`,
      body,
      { method, query: { stream_token: draft.stream_token } },
    );
  }
  reply(draft: Draft, text: string) {
    return this.draft(draft, "reply", {
      message_id: crypto.randomUUID(),
      text,
    });
  }
  confirm(draft: Draft) {
    return this.draft<Receipt>(draft, "confirm");
  }
  upload(draft: Draft, file: File) {
    const form = new FormData();
    form.append("file", file);
    return this.draft(draft, "attachments", form);
  }
  status(id: string, receipt = "") {
    const path = `/api/grievances/${caseId(id)}`;
    return receipt
      ? this.request<CaseStatus>(path + "/private-status", {
          receipt_token: receipt,
        })
      : this.request<CaseStatus>(path, undefined, { auth: true });
  }
  feedback(id: string, decision: string, receipt: string, note: string) {
    return this.request(
      `/api/grievances/${caseId(id)}/feedback`,
      {
        decision,
        ...(receipt ? { receipt_token: receipt } : {}),
        ...(note ? { note } : {}),
      },
      { auth: true },
    );
  }
  attachment(path: string, draft?: Draft) {
    const url = new URL(path, this.base || window.location.origin);
    if (
      url.origin !== new URL(this.base || window.location.origin).origin ||
      !url.pathname.startsWith("/api/attachments/")
    )
      return "";
    if (draft?.stream_token)
      url.searchParams.set("stream_token", draft.stream_token);
    return url.toString();
  }
}
export const api = new CitizenApi();
