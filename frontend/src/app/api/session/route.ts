import { NextResponse } from "next/server";
import { BACKEND_URL, clearApiKey, forwardedFor, isSameOrigin, storeApiKey } from "@/lib/server/backend";

/**
 * POST {}            -> registers a new account, returns its secrets ONCE, keeps the key in an httpOnly cookie.
 * POST {api_key}     -> verifies an existing key against the backend, then stores it the same way.
 */
export async function POST(request: Request) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Forbidden" }, { status: 403 });
  }

  const body = (await request.json().catch(() => ({}))) as { api_key?: unknown };
  if (typeof body.api_key === "string" && body.api_key.length > 0) {
    const check = await fetch(`${BACKEND_URL}/clients/me`, { headers: { "X-API-Key": body.api_key } });
    if (!check.ok) {
      return NextResponse.json({ detail: "Clé API invalide." }, { status: 401 });
    }
    await storeApiKey(body.api_key);
    return NextResponse.json({ status: "connected" });
  }

  const res = await fetch(`${BACKEND_URL}/clients/register`, { method: "POST", headers: forwardedFor(request) });
  const data = await res.json();
  if (!res.ok) {
    return NextResponse.json(data, { status: res.status });
  }
  await storeApiKey(data.api_key);
  return NextResponse.json(data, { status: 201, headers: { "Cache-Control": "no-store" } });
}

export async function DELETE(request: Request) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Forbidden" }, { status: 403 });
  }
  await clearApiKey();
  return new NextResponse(null, { status: 204 });
}
