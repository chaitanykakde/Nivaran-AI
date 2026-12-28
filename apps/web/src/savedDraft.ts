import type { Draft } from "./api";
import { readStore, saveStore } from "./shared";

export type Turn = { text: string; user: boolean };
export type SavedDraft = {
  owner: string;
  draft: Draft | null;
  turns: Turn[];
  text: string;
  /** The message being sent. Reusing its ID prevents a double entry. */
  pending: { id: string; text: string; at: number } | null;
};
const KEY = "nivaran-react-draft";

/** An unfinished report from this browser tab, if it belongs to this citizen. */
export function readSavedDraft(owner: string): SavedDraft | null {
  const saved = readStore<SavedDraft | null>(KEY, null);
  return saved?.owner === owner && Array.isArray(saved.turns) ? saved : null;
}

/**
 * Confidential reports are never written to the device. The Google address is
 * left out because it must not be stored; it is looked up again when needed.
 */
export function saveDraft(value: SavedDraft, confidential: boolean) {
  if (
    confidential ||
    (!value.draft && !value.text.trim() && !value.turns.length)
  ) {
    clearSavedDraft();
    return;
  }
  saveStore(KEY, {
    ...value,
    draft: value.draft && { ...value.draft, google_address_suggestion: null },
  });
}

export function clearSavedDraft() {
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    /* Storage can be disabled. */
  }
}
