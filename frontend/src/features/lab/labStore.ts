/**
 * The drafts this browser can edit: draft id + edit key, in localStorage.
 *
 * There are no accounts yet. Whoever holds a draft's edit key can edit it;
 * clearing site data forgets the keys (the drafts stay on the server, but
 * this browser can no longer open them).
 */
const KEY = "mystery-engine:lab:drafts";

export interface DraftKey {
  id: string;
  token: string;
}

export function loadKeys(): DraftKey[] {
  try {
    const parsed: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(parsed)
      ? parsed.filter((k): k is DraftKey => typeof k?.id === "string" && typeof k?.token === "string").slice(0, 50)
      : [];
  } catch {
    return [];
  }
}

function saveKeys(keys: DraftKey[]): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(keys.slice(0, 50)));
  } catch {
    // Storage unavailable: the draft still works for this session.
  }
}

export function rememberKey(key: DraftKey): void {
  saveKeys([key, ...loadKeys().filter((k) => k.id !== key.id)]);
}

export function forgetKey(id: string): void {
  saveKeys(loadKeys().filter((k) => k.id !== id));
}

export function tokenFor(id: string): string | undefined {
  return loadKeys().find((k) => k.id === id)?.token;
}
