import type { NextRequest } from "next/server";
import { auth } from "@/lib/auth";
import { safeJoinProxyPath } from "@/lib/proxy-path";

const BODYLESS_METHODS = new Set(["GET", "HEAD"]);
const SAFE_UPSTREAM_RESPONSE_HEADERS = [
  "cache-control",
  "content-security-policy",
  "x-content-type-options",
] as const;

type RouteContext = { params: Promise<{ path: string[] }> };

function getFastApiBaseUrl(): string {
  return process.env.FASTAPI_BASE_URL || "http://localhost:8000";
}

// Returns null if `path` contains a traversal segment — see BTGAI-2751.
// Per-segment encodeURIComponent alone does not prevent this: fetch's
// internal URL parser normalizes ../ segments in its input regardless of
// what characters were percent-escaped, so an encoded ".." still collapses
// the "/api/" prefix once it reaches fetch.
function buildUpstreamUrl(request: NextRequest, path: string[]): string | null {
  const safePath = safeJoinProxyPath(path);
  if (safePath === null) return null;
  return `${getFastApiBaseUrl()}/api/${safePath}${request.nextUrl.search}`;
}

async function getSessionIdToken(): Promise<string | undefined> {
  try {
    const session = await auth();
    return (session as { idToken?: string } | null)?.idToken;
  } catch {
    return undefined;
  }
}

async function buildForwardHeaders(request: NextRequest): Promise<Headers> {
  const headers = new Headers();
  const accept = request.headers.get("accept");
  const contentType = request.headers.get("content-type");
  const oktaSession = request.cookies.get("okta1_session")?.value;
  const idToken = await getSessionIdToken();

  if (accept) headers.set("Accept", accept);
  if (contentType) headers.set("Content-Type", contentType);
  if (oktaSession) headers.set("Cookie", `okta1_session=${oktaSession}`);
  if (idToken) headers.set("Authorization", `Bearer ${idToken}`);
  // Advisory log tag so the Studio API can tell which interface a request came from.
  headers.set("X-Okta-One-Client", "studio-web");

  return headers;
}

function responseHeadersFrom(upstream: Response): Headers {
  const headers = new Headers();
  const contentType = upstream.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);
  for (const name of SAFE_UPSTREAM_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  // The Studio API stamps every response with the id its logs were written under, so a user
  // can quote it when reporting a failure. Without forwarding it the browser never sees it.
  const requestId = upstream.headers.get("x-request-id");
  if (requestId) headers.set("X-Request-ID", requestId);
  if (contentType?.includes("text/event-stream")) {
    headers.set("Cache-Control", "no-cache");
    headers.set("Connection", "keep-alive");
    headers.set("X-Accel-Buffering", "no");
  }
  return headers;
}

function buildForwardBody(request: NextRequest): BodyInit | undefined {
  if (BODYLESS_METHODS.has(request.method.toUpperCase())) return undefined;
  return request.body ?? undefined;
}

async function proxyStudioRequest(
  request: NextRequest,
  context: RouteContext,
): Promise<Response> {
  const { path } = await context.params;
  const upstreamUrl = buildUpstreamUrl(request, path);
  if (upstreamUrl === null) {
    return new Response("Not found", { status: 404 });
  }
  const upstream = await fetch(upstreamUrl, {
    method: request.method,
    headers: await buildForwardHeaders(request),
    body: buildForwardBody(request),
    cache: "no-store",
    // @ts-expect-error -- Node fetch supports duplex for streamed request bodies.
    duplex: "half",
  });

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeadersFrom(upstream),
  });
}

export const GET = proxyStudioRequest;
export const HEAD = proxyStudioRequest;
export const POST = proxyStudioRequest;
export const PUT = proxyStudioRequest;
export const PATCH = proxyStudioRequest;
export const DELETE = proxyStudioRequest;
