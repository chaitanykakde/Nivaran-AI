import type {
  CategoryId,
  DepartmentId,
  PolicyDraftMetadata,
  PolicyVersion,
} from "../../../packages/contracts/types/policy";

export type Card = {
  category_id?: CategoryId;
  category_label?: string;
  responsible_department_id?: DepartmentId;
  broad_location_taluka?: string;
  broad_location_locality?: string;
  latitude?: number;
  longitude?: number;
  location_source?: string;
  address?: string;
  address_from_gps?: boolean;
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
export type Draft = PolicyDraftMetadata & {
  draft_id: string;
  receipt?: Receipt | null;
  stream_token?: string;
  status: string;
  citizen_message?: string;
  questions?: string[];
  reminders?: string[];
  intent?: string;
  ui_actions?: Array<{
    type?: string;
    action?: string;
    [key: string]: unknown;
  }>;
  missing_required_fields?: string[];
  draft_card: Card;
  google_address_suggestion?: string | null;
  attachments?: Attachment[];
  needs_location_triage?: boolean;
};
export type CaseStage = {
  key: string;
  state: string;
  at?: string | null;
  detail?: string | null;
  due_at?: string | null;
};
export type Escalation = {
  level: "DUTY" | "SUPERVISOR" | "SENIOR";
  service_due_at: string;
  level_due_at: string;
  policy_version: string;
  intervention_required: boolean;
  history: Array<{
    event_id: string;
    kind: string;
    to_level: string;
    occurred_at: string;
    level_due_at: string;
  }>;
  notifications: Array<{ kind: string; level: string; delivered_at: string }>;
};
export type CaseStatus = PolicyDraftMetadata & {
  escalation?: Escalation | null;
  policy_version?: PolicyVersion | null;
  grievance_id: string;
  status: string;
  category_label?: string;
  responsible_department_id?: string;
  scrubbed_summary?: string;
  current_stage?: string;
  stages?: CaseStage[];
  official_notices?: {
    notice_id: string;
    revision: number;
    title: string;
    summary_en: string;
    citizen_next_steps: string[];
    source_url: string | null;
  }[];
  resolution_attachments?: Attachment[];
  attachments?: Attachment[];
  [key: string]: unknown;
};
export type Receipt = {
  policy_version?: PolicyVersion | null;
  grievance_id: string;
  receipt_token?: string;
  status: string;
  category_label?: string;
  responsible_department_id?: string;
  [key: string]: unknown;
};
export type CaseMessage = {
  id: string;
  sender_role: string;
  body: string;
  created_at: string;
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
      headers?: Record<string, string>;
      signal?: AbortSignal;
    } = {},
  ): Promise<T> {
    const q = options.query ? `?${new URLSearchParams(options.query)}` : "";
    const headers = new Headers(options.headers);
    if (options.auth && this.token)
      headers.set("Authorization", `Bearer ${this.token}`);
    if (body instanceof Blob) headers.set("Content-Type", body.type);
    else if (body !== undefined && !(body instanceof FormData))
      headers.set("Content-Type", "application/json");
    const controller = new AbortController();
    const abort = () => controller.abort();
    options.signal?.addEventListener("abort", abort, { once: true });
    if (options.signal?.aborted) abort();
    const timer = setTimeout(() => controller.abort(), 45000);
    try {
      const response = await this.transport(`${this.base}${path}${q}`, {
        method: options.method || (body !== undefined ? "POST" : "GET"),
        headers,
        body:
          body === undefined
            ? undefined
            : body instanceof FormData || body instanceof Blob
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
      options.signal?.removeEventListener("abort", abort);
    }
  }
  speechStatus() {
    return this.request<{ available: boolean; live?: boolean }>(
      "/api/speech/status",
    );
  }
  transcribe(audio: Blob, language: string) {
    return this.request<{ transcript: string; language: string }>(
      "/api/speech/stt",
      audio,
      { query: { language_hint: language } },
    );
  }
  messages(id: string, receipt: string) {
    return this.request<{ messages: CaseMessage[] }>(
      `/api/grievances/${caseId(id)}/messages`,
      undefined,
      {
        auth: true,
        headers: receipt ? { "X-Case-Receipt": receipt } : undefined,
      },
    );
  }
  sendMessage(id: string, body: string, receipt: string) {
    return this.request(
      `/api/grievances/${caseId(id)}/messages`,
      { body, ...(receipt ? { receipt_token: receipt } : {}) },
      { auth: true },
    );
  }
  async login(email: string, password: string, contact?: { full_name: string; mobile_number: string }) {
    if (contact) await this.request("/api/citizen/signup/web", { email, password, ...contact }, { auth: false });
    const account = await this.request<Account>("/api/citizen/login", { email, password }, { auth: false });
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
  cases(limit = 10, offset = 0) {
    return this.request<{ grievances: CaseStatus[]; total: number }>(
      `/api/citizen/grievances?limit=${limit}&offset=${offset}`,
      undefined,
      { auth: true },
    );
  }
  start(
    text: string,
    language: string,
    anonymous: boolean,
    privacy: boolean,
    transcriptSource = "client_stt",
  ) {
    return this.request<Draft>(
      "/api/intake/session/start",
      {
        channel: "WEB",
        message_id: crypto.randomUUID(),
        text,
        transcript_source: transcriptSource,
        language_code: language,
        privacy_requested: privacy,
      },
      { auth: !anonymous },
    );
  }
  async streamChat(
    body: Record<string, unknown>,
    options: { auth?: boolean; token?: string; signal: AbortSignal },
    onDelta: (text: string) => void,
    onProgress: (stage: string) => void = () => {},
  ): Promise<Draft> {
    const path = "/api/intake/chat";
    const query = options.token ? { stream_token: options.token } : undefined;
    const suffix = query ? `?${new URLSearchParams(query)}` : "";
    const headers = new Headers({
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    });
    if (options.auth && this.token)
      headers.set("Authorization", `Bearer ${this.token}`);
    const stream = new AbortController();
    const abort = () => stream.abort();
    options.signal.addEventListener("abort", abort, { once: true });
    const timer = setTimeout(abort, 45000);
    let reader: ReadableStreamDefaultReader<Uint8Array> | undefined;
    try {
      if (options.signal.aborted)
        throw new DOMException("Aborted", "AbortError");
      const response = await this.transport(
        `${this.base}${path}/stream${suffix}`,
        {
          method: "POST",
          headers,
          body: JSON.stringify(body),
          signal: stream.signal,
          cache: "no-store",
        },
      );
      if (
        !response.ok ||
        !response.headers.get("Content-Type")?.includes("text/event-stream") ||
        !response.body
      )
        throw new Error("Intake streaming is unavailable");
      reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) throw new Error("The intake stream ended early");
        buffer += decoder.decode(value, { stream: true });
        let boundary = /\r?\n\r?\n/.exec(buffer);
        while (boundary) {
          const lines = buffer.slice(0, boundary.index).split(/\r?\n/);
          buffer = buffer.slice(boundary.index + boundary[0].length);
          const event = lines
            .find((line) => line.startsWith("event:"))
            ?.slice(6)
            .trim();
          const data = lines
            .filter((line) => line.startsWith("data:"))
            .map((line) => line.slice(5).trimStart())
            .join("\n");
          if (event === "error")
            throw new Error("The intake stream could not finish");
          if (event === "progress") onProgress(JSON.parse(data).stage);
          if (event === "delta") onDelta(JSON.parse(data).text);
          if (event === "done") return JSON.parse(data) as Draft;
          boundary = /\r?\n\r?\n/.exec(buffer);
        }
      }
    } catch (error) {
      if (options.signal.aborted) throw error;
      return this.request<Draft>(path, body, {
        auth: options.auth,
        query,
        signal: options.signal,
      });
    } finally {
      clearTimeout(timer);
      options.signal.removeEventListener("abort", abort);
      void reader?.cancel().catch(() => {});
      stream.abort();
    }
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
  accountDrafts() {
    return this.request<{ drafts: { draft_id: string; category_label: string | null; status: string; updated_at: string; reply_requested: boolean }[] }>(
      "/api/citizen/drafts", undefined, { auth: true },
    );
  }
  reopenAccountDraft(id: string) {
    return this.request<Draft>(`/api/citizen/drafts/${encodeURIComponent(id)}/resume`, {}, { auth: true });
  }
  resume(draft: Draft) {
    return this.request<Draft>(
      `/api/intake/session/${encodeURIComponent(draft.draft_id)}`,
      undefined,
      { query: { stream_token: draft.stream_token || "" } },
    );
  }
  recoverStart(operation: {
    message_id: string;
    access_token: string;
    channel: string;
  }) {
    const { message_id, access_token, channel } = operation;
    return this.request<Draft>("/api/intake/session/recover-start", {
      message_id,
      access_token,
      channel,
    });
  }
  submitRecoverable(operation: {
    draft_id: string;
    stream_token: string;
    recovery_token: string;
  }) {
    return this.request<Receipt>(
      `/api/intake/session/${operation.draft_id}/submit`,
      { recovery_token: operation.recovery_token },
      { headers: { Authorization: `Bearer ${operation.stream_token}` } },
    );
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
  casePolicyAnswers(
    id: string,
    answers: NonNullable<PolicyDraftMetadata["policy_answers"]>,
    receipt: string,
  ) {
    return this.request<CaseStatus>(
      `/api/grievances/${caseId(id)}/policy-answers`,
      {
        policy_answers: answers,
        ...(receipt ? { receipt_token: receipt } : {}),
      },
      { auth: true },
    );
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
