/**
 * Authenticated proxy from Studio's origin to okta-one's ("Dex") BFF api.
 *
 * `/api/okta-one/auth/me` -> `${OKTA_ONE_API_BASE_URL}/api/v1/auth/me`
 * `/api/okta-one/v2/langgraph/threads/{id}/interrupt` -> `.../api/v2/langgraph/threads/{id}/interrupt`
 * (a leading `v2` path segment targets okta-one's v2 API; everything else defaults to v1.)
 *
 * Why this works with no change on okta-one's side: okta-one sets `okta1_session`
 * with `Domain=one.<env>.atko.ai`, and a Domain cookie is sent to that domain AND
 * every subdomain — so the browser already attaches it to requests to Studio at
 * `studio.one.<env>.atko.ai`. We read it server-side and replay it upstream, where
 * okta-one's `web_ui_adapter` validates it. Because the upstream hop is
 * server-to-server, neither CORS nor SameSite is involved.
 *
 * The user must have signed in to okta-one at least once for that cookie to exist;
 * `ConnectOktaResources` (features/connections) gets it through the top-level
 * redirect in the sibling `connect` route.
 *
 * Two traps this route exists to avoid:
 *
 *  1. **Never forward Studio's `Authorization` header.** okta-one's
 *     `_select_auth_adapter` tries its Bearer adapter FIRST, and its
 *     `verify_access_token` pins the `cid` claim to okta-one's own client_id
 *     specifically so a Studio token cannot be replayed. Forwarding both
 *     credentials would make it choose the Bearer one and 401 — the cookie would
 *     never be looked at. Cookie only.
 *  2. **Only an allowlist of paths and methods is proxied** (ALLOWED_ROUTES). This route replays the
 *     user's okta-one session, so everything not listed is refused: that keeps
 *     login/callback/logout/exchange-code (which need real browser redirects and
 *     Set-Cookie writes; use a top-level navigation, see features/connections) and
 *     `auth/resolve-agent-token` (mints agent access tokens) out of reach.
 */
import { createHash } from "node:crypto";
import type { NextRequest } from "next/server";
import { auth } from "@/lib/auth";

const BODYLESS_METHODS = new Set(["GET", "HEAD"]);

/**
 * Stable short digest of a credential, so the same cookie can be correlated with
 * okta-one's own logs without the value ever being written down. Truncated SHA-256 —
 * never log the cookie itself; it is a live session credential.
 */
function fingerprint(value: string): string {
  return createHash("sha256").update(value).digest("hex").slice(0, 8);
}

// okta-one's api base (e.g. https://api.one.dev.atko.ai) — its *api* host, not its
// web host. Also used by the sibling `connect` route to start the login. Server-side
// only: this must not become NEXT_PUBLIC_, or the browser would be able to target
// okta-one directly and bypass the guards below. Empty disables the proxy.
function getOktaOneApiBaseUrl(): string {
  return process.env.OKTA_ONE_API_BASE_URL ?? "";
}

/**
 * The only okta-one operations Studio's browser code uses (see lib/oktaOneApi.ts), each
 * pinned to the HTTP methods it is used with. Anything else is refused. `*` matches
 * exactly one non-empty segment (a thread id). `auth/resolve-agent-token` is deliberately
 * absent: it hands the browser an agent access token, and nothing in Studio needs one.
 */
const ALLOWED_ROUTES: ReadonlyArray<{
  path: readonly string[];
  methods: readonly string[];
}> = [
  { path: ["auth", "me"], methods: ["GET"] },
  { path: ["langgraph", "threads"], methods: ["GET", "POST"] },
  { path: ["langgraph", "threads", "*", "history"], methods: ["GET"] },
  {
    path: ["v2", "langgraph", "threads", "*", "runs", "stream"],
    methods: ["POST"],
  },
  {
    path: ["v2", "langgraph", "threads", "*", "interrupt"],
    methods: ["GET"],
  },
];

/**
 * Query parameter names that look like they carry a credential. Rejected at this
 * boundary because the query is forwarded upstream, where it lands in okta-one's
 * shared access logs; credentials travel in headers or the session cookie only.
 */
const CREDENTIAL_PARAM_PATTERN =
  /token|secret|password|passwd|authorization|api[_-]?key|cookie/i;

function hasCredentialQueryParam(request: NextRequest): boolean {
  for (const name of request.nextUrl.searchParams.keys()) {
    if (CREDENTIAL_PARAM_PATTERN.test(name)) return true;
  }
  return false;
}

/** Strips a leading `v2` segment, defaulting to `v1` otherwise. Shared by the
 * unsafe-segment check and URL building so both agree on which segments are the
 * actual okta-one path vs. the version marker. */
function splitVersion(path: string[]): {
  version: "v1" | "v2";
  rest: string[];
} {
  return path[0] === "v2"
    ? { version: "v2", rest: path.slice(1) }
    : { version: "v1", rest: path };
}

function findAllowedRoute(path: string[]) {
  return ALLOWED_ROUTES.find(
    ({ path: pattern }) =>
      pattern.length === path.length &&
      pattern.every((segment, i) => segment === "*" || segment === path[i]),
  );
}

/** Reject anything that could climb out of /api/{version}/, produce an empty
 * segment, or leave no real path after stripping a leading `v2` marker. */
function hasUnsafeSegment(path: string[]): boolean {
  return (
    path.length === 0 ||
    splitVersion(path).rest.length === 0 ||
    path.some(
      (segment) => segment === "" || segment === "." || segment === "..",
    )
  );
}

function buildUpstreamUrl(request: NextRequest, path: string[]): string {
  const { version, rest } = splitVersion(path);
  const safePath = rest.map(encodeURIComponent).join("/");
  return `${getOktaOneApiBaseUrl().replace(/\/$/, "")}/api/${version}/${safePath}${request.nextUrl.search}`;
}

function buildForwardHeaders(request: NextRequest): Headers | null {
  const headers = new Headers();
  const accept = request.headers.get("accept");
  const contentType = request.headers.get("content-type");
  const oktaSession = request.cookies.get("okta1_session")?.value;

  if (!oktaSession) return null;

  if (accept) headers.set("Accept", accept);
  if (contentType) headers.set("Content-Type", contentType);
  headers.set("Cookie", `okta1_session=${oktaSession}`);

  // Client/traffic tags for okta-one's log routing. Set unconditionally and never read
  // from the incoming request, so the browser cannot choose them. Values follow the
  // tagging contract (libs/python/observability client_context.py).
  headers.set("X-Okta-One-Client", "studio-web");
  headers.set("X-Okta-One-Traffic", "organic_testers");

  // Deliberately no Authorization header — see trap 1 above.
  return headers;
}

function responseHeadersFrom(upstream: Response): Headers {
  const headers = new Headers();
  const contentType = upstream.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);
  if (contentType?.includes("text/event-stream")) {
    headers.set("Cache-Control", "no-cache");
    headers.set("Connection", "keep-alive");
    headers.set("X-Accel-Buffering", "no");
  }
  // Set-Cookie is intentionally NOT relayed: nothing reachable here is supposed to
  // write okta-one's session (ALLOWED_ROUTES), so a Set-Cookie would be a signal
  // something unexpected happened, not something to pass to the browser.
  return headers;
}

function json(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

async function proxyOktaOneRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  const { path } = await context.params;

  if (!getOktaOneApiBaseUrl()) {
    return json({ error: "okta_one_not_configured" }, 503);
  }
  const route = hasUnsafeSegment(path) ? undefined : findAllowedRoute(path);
  if (!route) {
    return json({ error: "path_not_proxyable" }, 400);
  }
  if (hasCredentialQueryParam(request)) {
    return json({ error: "credential_in_query_rejected" }, 400);
  }
  if (!route.methods.includes(request.method.toUpperCase())) {
    return json({ error: "method_not_allowed" }, 405);
  }

  // Studio's own session is required so this cannot be driven by anyone who is not
  // signed in here, even though the upstream credential is the caller's own cookie.
  const session = await auth().catch(() => null);
  if (!session) {
    return json({ error: "not_authenticated" }, 401);
  }

  const headers = buildForwardHeaders(request);
  if (!headers) {
    // No okta-one session in this browser yet — the caller should point the user
    // at the "Connect Okta One Agents" button rather than retrying.
    return json({ error: "okta_one_session_missing" }, 428);
  }

  const upstreamUrl = buildUpstreamUrl(request, path);
  // Logged without the query string: a caller can put a credential or user data in it,
  // and these lines are shipped to shared log storage.
  const loggedUpstream = upstreamUrl.split("?")[0];
  const startedAt = Date.now();
  console.log("okta_one_proxy_request", {
    method: request.method,
    upstream: loggedUpstream,
    // Which credential went upstream, and only which — the cookie itself never appears.
    cookie_fp: fingerprint(request.cookies.get("okta1_session")?.value ?? ""),
    // Pinned false by design (trap 1). Logged so a regression is visible, not inferred.
    forwarded_authorization: headers.has("Authorization"),
  });

  let upstream: Response;
  try {
    upstream = await fetch(upstreamUrl, {
      method: request.method,
      headers,
      body: BODYLESS_METHODS.has(request.method.toUpperCase())
        ? undefined
        : (request.body ?? undefined),
      cache: "no-store",
      redirect: "manual",
      // @ts-expect-error -- Node fetch supports duplex for streamed request bodies.
      duplex: "half",
    });
  } catch {
    console.error("okta_one_proxy_unreachable", {
      upstream: loggedUpstream,
      duration_ms: Date.now() - startedAt,
    });
    return json({ error: "okta_one_unreachable" }, 502);
  }

  console.log("okta_one_proxy_response", {
    upstream: loggedUpstream,
    status: upstream.status,
    duration_ms: Date.now() - startedAt,
  });

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeadersFrom(upstream),
  });
}

export const GET = proxyOktaOneRequest;
export const POST = proxyOktaOneRequest;
export const PUT = proxyOktaOneRequest;
export const PATCH = proxyOktaOneRequest;
export const DELETE = proxyOktaOneRequest;
