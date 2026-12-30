import type { Draft } from "./api";

export type PendingSubmission = {
  owner: string;
  draft_id: string;
  stream_token: string;
  recovery_token: string;
  created_at: number;
};
const KEY = "nivaran-pending-submission";

/** Only an explicitly confirmed operation: no complaint, address, audio or map text. */
export function pendingSubmission(owner: string): PendingSubmission | null {
  try {
    const item = JSON.parse(localStorage.getItem(KEY) || "null");
    return item?.owner === owner ? item : null;
  } catch {
    return null;
  }
}
export function queueSubmission(
  owner: string,
  draft: Draft,
): PendingSubmission {
  const previous = pendingSubmission(owner);
  if (previous && previous.draft_id === draft.draft_id) return previous;
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  const item = {
    owner,
    draft_id: draft.draft_id,
    stream_token: draft.stream_token || "",
    recovery_token: Array.from(bytes, (b) =>
      b.toString(16).padStart(2, "0"),
    ).join(""),
    created_at: Date.now(),
  };
  // If private storage is unavailable, do not pretend the operation is durable.
  localStorage.setItem(KEY, JSON.stringify(item));
  return item;
}
export function clearPendingSubmission(owner: string) {
  if (pendingSubmission(owner)) localStorage.removeItem(KEY);
}

const START = "nivaran-pending-start";
export type PendingStart = {
  owner: string;
  message_id: string;
  access_token: string;
  channel: "WEB";
};
export function pendingStart(owner: string): PendingStart | null {
  try {
    const value = JSON.parse(localStorage.getItem(START) || "null");
    return value?.owner === owner ? value : null;
  } catch {
    return null;
  }
}
export function queueStart(owner: string, message_id: string): PendingStart {
  const previous = pendingStart(owner);
  if (previous?.message_id === message_id) return previous;
  const access_token = Array.from(
    crypto.getRandomValues(new Uint8Array(32)),
    (byte) => byte.toString(16).padStart(2, "0"),
  ).join("");
  const value: PendingStart = {
    owner,
    message_id,
    access_token,
    channel: "WEB",
  };
  localStorage.setItem(START, JSON.stringify(value));
  return value;
}
export function clearPendingStart(owner: string) {
  if (pendingStart(owner)) localStorage.removeItem(START);
}
