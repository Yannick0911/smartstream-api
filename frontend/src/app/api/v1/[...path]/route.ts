import { NextResponse } from "next/server";
import { BACKEND_URL, forwardedFor, isSameOrigin, readApiKey } from "@/lib/server/backend";

/** Only the routes the dashboard needs are reachable through the proxy. */
const ALLOWED = [
  /^analyze$/,
  /^analyze\/[\w-]{1,64}$/,
  /^clients\/me$/,
  /^clients\/webhook$/,
  /^videos\/[\w.:-]{1,255}\/markers$/,
];

async function proxy(request: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const path = (await params).path.join("/");
  if (!ALLOWED.some((rule) => rule.test(path))) {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }
  if (request.method !== "GET" && !isSameOrigin(request)) {
    return NextResponse.json({ detail: "Forbidden" }, { status: 403 });
  }
  const apiKey = await readApiKey();
  if (!apiKey) {
    return NextResponse.json({ detail: "Aucune session. Créez ou connectez une clé API." }, { status: 401 });
  }

  const res = await fetch(`${BACKEND_URL}/${path}`, {
    method: request.method,
    headers: { "Content-Type": "application/json", "X-API-Key": apiKey, ...forwardedFor(request) },
    body: request.method === "GET" ? undefined : await request.text(),
    signal: AbortSignal.timeout(15000),
  });
  return new NextResponse(res.body, {
    status: res.status,
    headers: { "Content-Type": res.headers.get("Content-Type") ?? "application/json", "Cache-Control": "no-store" },
  });
}

export { proxy as GET, proxy as POST, proxy as PUT };
