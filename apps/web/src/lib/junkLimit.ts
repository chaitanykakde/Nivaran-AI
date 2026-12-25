const STRIKES_KEY = 'nivaran.junk.strikes'
const LOCK_KEY = 'nivaran.junk.lock'
const STRIKE_LIMIT = 6
const BLOCK_MS = 15 * 60 * 1000

function readInt(key: string): number {
  try {
    return Number.parseInt(sessionStorage.getItem(key) || '0', 10) || 0
  } catch {
    return 0
  }
}

export function isJunkLocked(): boolean {
  try {
    const until = Number.parseInt(sessionStorage.getItem(LOCK_KEY) || '0', 10) || 0
    if (until && Date.now() < until) return true
    if (until) {
      sessionStorage.removeItem(LOCK_KEY)
      sessionStorage.removeItem(STRIKES_KEY)
    }
  } catch {
    /* ignore */
  }
  return false
}

export function lockJunk(): void {
  try {
    sessionStorage.setItem(LOCK_KEY, String(Date.now() + BLOCK_MS))
  } catch {
    /* ignore */
  }
}

/** Count a greeting/junk attempt. Returns true when the client is now locked. */
export function recordJunkStrike(): boolean {
  if (isJunkLocked()) return true
  const next = readInt(STRIKES_KEY) + 1
  try {
    sessionStorage.setItem(STRIKES_KEY, String(next))
  } catch {
    /* ignore */
  }
  if (next >= STRIKE_LIMIT) {
    lockJunk()
    return true
  }
  return false
}
