const COOKIE_NAME = "smartstream_api_key";
const ONE_YEAR_SECONDS = 31536000;
const listeners = new Set<() => void>();

/**
 * Subscribe to key changes so components can bind through useSyncExternalStore
 * instead of mirroring the cookie into local state via an effect.
 */
export function subscribeToApiKey(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/**
 * Read the client API key previously issued by the backend.
 * Returns an empty string when running server-side or when no key is stored.
 */
export function readStoredApiKey(): string {
  if (typeof document === "undefined") {
    return "";
  }

  const match = document.cookie.match(new RegExp(`(?:^|; )${COOKIE_NAME}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : "";
}

/**
 * Persist the API key in a cookie rather than localStorage, which narrows the
 * XSS exfiltration surface via SameSite=Strict.
 */
export function storeApiKey(apiKey: string): void {
  if (typeof document === "undefined") {
    return;
  }

  const value = encodeURIComponent(apiKey);
  document.cookie = `${COOKIE_NAME}=${value}; path=/; max-age=${ONE_YEAR_SECONDS}; SameSite=Strict; Secure`;
  listeners.forEach((listener) => listener());
}
