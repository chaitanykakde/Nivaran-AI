// Instant client-side input guard mirroring the server's junk-input rule.
// This is purely for snappy UX and to avoid wasting network calls — the server
// still enforces the same rule authoritatively. Reject empty, too-short, or
// greeting-only text before any request is made.

const GREETINGS = new Set(
  [
    // English
    'hi',
    'hey',
    'hello',
    'ok',
    'okay',
    'thanks',
    'thank you',
    'thankyou',
    'ty',
    'yo',
    'hiya',
    'test',
    'na',
    'yes',
    'no',
    'good morning',
    'good evening',
    // Hindi / Marathi (Devanagari)
    'नमस्कार',
    'नमस्ते',
    'धन्यवाद',
    'हाय',
    'हॅलो',
    'हैलो',
    'ठीक',
    'ठीक है',
    'हो',
    'नाही',
    'हाँ',
    'जी',
  ].map((s) => s.toLowerCase()),
)

export type GuardResult = { ok: true } | { ok: false; reason: 'empty' | 'short' | 'greeting' }

/** Validate the INITIAL grievance text (strict). */
export function guardGrievance(raw: string): GuardResult {
  const text = raw.trim()
  if (!text) return { ok: false, reason: 'empty' }

  // Strip punctuation/emoji for the greeting + length check.
  const normalized = text
    .toLowerCase()
    .replace(/[!.,?;:'"()\-–—…]/g, '')
    .replace(/\s+/g, ' ')
    .trim()

  if (normalized.length < 5) return { ok: false, reason: 'short' }
  if (GREETINGS.has(normalized)) return { ok: false, reason: 'greeting' }

  // Also catch "hi there", "hello ok thanks" style greeting-only phrases.
  const words = normalized.split(' ')
  if (words.length <= 3 && words.every((w) => GREETINGS.has(w))) {
    return { ok: false, reason: 'greeting' }
  }
  return { ok: true }
}

/** Lighter guard for REPLIES (answers may legitimately be short, e.g. a place). */
export function guardReply(raw: string): GuardResult {
  const text = raw.trim()
  if (!text) return { ok: false, reason: 'empty' }
  const normalized = text
    .toLowerCase()
    .replace(/[!.,?;:'"()\-–—…]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  if (GREETINGS.has(normalized)) return { ok: false, reason: 'greeting' }
  const words = normalized.split(' ')
  if (words.length <= 3 && words.every((w) => GREETINGS.has(w))) {
    return { ok: false, reason: 'greeting' }
  }
  return { ok: true }
}
