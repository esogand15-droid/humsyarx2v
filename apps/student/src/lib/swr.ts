/* Stale-while-revalidate cache for screen data.
   A revisited screen paints its last data at once and refreshes in the background,
   so the skeleton shows only on the very first visit of a tab session.
   Memory first, sessionStorage second (survives a reload, dies with the tab).
   Cleared on sign-out so the next account never sees the previous one's data. */

const PREFIX = 'hy-swr:';
/** G4 (AUDIT): entries expire and the sessionStorage mirror is size-capped —
   a long-lived tab must not accumulate unbounded stale screen data. */
const DEFAULT_TTL_MS = 5 * 60 * 1000;
const MAX_KEYS = 120;
const MAX_JSON_BYTES = 256 * 1024;

type Entry = { v: unknown; t: number };
const mem = new Map<string, Entry>();

function fresh<T>(e: Entry | undefined): T | undefined {
  if (!e) return undefined;
  if (Date.now() - e.t > DEFAULT_TTL_MS) return undefined;
  return e.v as T;
}

export function peek<T>(key: string): T | undefined {
  const hit = fresh<T>(mem.get(key));
  if (hit !== undefined) return hit;
  if (mem.has(key)) mem.delete(key); // expired — drop it before hitting storage
  try {
    const raw = sessionStorage.getItem(PREFIX + key);
    if (raw) {
      const parsed = JSON.parse(raw) as Entry;
      const value = fresh<T>(parsed && typeof parsed === 'object' ? parsed : undefined);
      if (value !== undefined) {
        mem.set(key, { v: value, t: parsed.t });
        return value;
      }
      sessionStorage.removeItem(PREFIX + key);
    }
  } catch {
    /* storage blocked or corrupt entry: behave as a cold cache */
  }
  return undefined;
}

export function put<T>(key: string, value: T): T {
  const entry: Entry = { v: value, t: Date.now() };
  mem.delete(key);
  mem.set(key, entry);
  while (mem.size > MAX_KEYS) {
    const oldest = mem.keys().next();
    if (oldest.done) break;
    mem.delete(oldest.value);
    try { sessionStorage.removeItem(PREFIX + oldest.value); } catch { /* ignore */ }
  }
  try {
    const json = JSON.stringify(entry);
    if (json.length <= MAX_JSON_BYTES) sessionStorage.setItem(PREFIX + key, json);
    else sessionStorage.removeItem(PREFIX + key); // too big for the mirror — memory still serves it
  } catch {
    /* quota or private mode: memory cache still works */
  }
  return value;
}

export function clearCache(): void {
  mem.clear();
  try {
    for (let i = sessionStorage.length - 1; i >= 0; i--) {
      const k = sessionStorage.key(i);
      if (k?.startsWith(PREFIX)) sessionStorage.removeItem(k);
    }
  } catch {
    /* nothing to clear */
  }
}
