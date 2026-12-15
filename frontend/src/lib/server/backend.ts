import "server-only";
import { cookies } from "next/headers";

/** Server-side only: the browser never learns the backend address nor the API key. */
export const BACKEND_URL = process.env.SMARTSTREAM_API_URL ?? "http://localhost:8000/api/v1";
export const SESSION_COOKIE = "ss_session";

export async function readApiKey(): Promise<string | undefined> {
  return (await cookies()).get(SESSION_COOKIE)?.value;
}

export async function storeApiKey(apiKey: string): Promise<void> {
  (await cookies()).set(SESSION_COOKIE, apiKey, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "strict",
    path: "/api",
    maxAge: 60 * 60 * 24 * 30,
  });
}

export async function clearApiKey(): Promise<void> {
  (await cookies()).delete({ name: SESSION_COOKIE, path: "/api" });
}

/** Mutations must come from our own pages: SameSite=Strict plus an Origin check defeats CSRF. */
export function isSameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  return origin !== null && new URL(origin).host === request.headers.get("host");
}

/** Forward the visitor IP so the backend rate limits per user, not per Next.js server. */
export function forwardedFor(request: Request): Record<string, string> {
  const ip = request.headers.get("x-forwarded-for");
  return ip ? { "X-Forwarded-For": ip } : {};
}
