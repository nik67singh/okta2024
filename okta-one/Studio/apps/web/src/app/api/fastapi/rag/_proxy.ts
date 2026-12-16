import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

const FASTAPI_BASE_URL = getFastApiBaseUrl();

type ProxyOpts = {
  method?: string;
  body?: any;
  query?: URLSearchParams;
};

export async function proxyRag(path: string, opts: ProxyOpts = {}) {
  const url = new URL(`${FASTAPI_BASE_URL}/api/rag${path}`);
  if (opts.query) {
    opts.query.forEach((v, k) => url.searchParams.set(k, v));
  }
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  // Use the ID token (not the access token): Okta access tokens don't carry
  // the `email` claim, so the backend's JWT decoder can't resolve the user.
  try {
    const session = await auth();
    const idToken = (session as any)?.idToken;
    if (idToken) headers.Authorization = `Bearer ${idToken}`;
  } catch {
    // auth() throws outside a request context; fall through unauthenticated.
  }
  const init: RequestInit = {
    method: opts.method || "GET",
    headers,
  };
  if (opts.body !== undefined) {
    init.body = JSON.stringify(opts.body);
  }
  const res = await fetch(url.toString(), init);
  const text = await res.text();
  let payload: any = text;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    // non-JSON response — return as-is
  }
  if (!res.ok) {
    return NextResponse.json(
      typeof payload === "object"
        ? payload
        : { error: payload || res.statusText },
      { status: res.status },
    );
  }
  return NextResponse.json(payload);
}

export async function readJson(request: NextRequest) {
  try {
    return await request.json();
  } catch {
    return undefined;
  }
}

export function passthroughQuery(request: NextRequest): URLSearchParams {
  const url = new URL(request.url);
  return url.searchParams;
}
