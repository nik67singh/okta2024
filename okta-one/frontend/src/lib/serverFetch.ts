/**
 * Shared server-side HTTP machinery for talking to FastAPI.
 *
 * All calls go to FastAPI over the internal network (API_INTERNAL_URL); the
 * browser never sees this URL. Every request flows through a Server Action or
 * a `/api/*` BFF route, which forwards only the user's `okta1_session` cookie
 * (analytics and third-party cookies are dropped before leaving Next.js).
 *
 * `apiClient.ts` and `langgraphClient.ts` are thin typed wrappers over this.
 */

const API_BASE =
  process.env.API_INTERNAL_URL?.replace(/\/$/, '') ?? 'http://localhost:8000';

const SESSION_COOKIE_NAME = 'okta1_session';

/**
 * Client tag read by the BFF (`RequestContextMiddleware`) and stamped into log
 * context and thread metadata. `X-Okta-One-Traffic` is intentionally not sent:
 * the BFF defaults it to `organic`. Advisory only; never used for authorization.
 */
const CLIENT_HEADER = 'X-Okta-One-Client';
const CLIENT_VALUE = 'okta-one-web';
let hasLoggedApiBase = false;

function logApiBaseOnce(): void {
  if (hasLoggedApiBase) return;
  hasLoggedApiBase = true;
  if (process.env.NODE_ENV !== 'production' || process.env.DEBUG_API) {
    console.info(`[serverFetch] BFF/API base URL: ${API_BASE}`);
  }
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string
  ) {
    super(`API error ${status}: ${detail}`);
    this.name = 'ApiError';
  }
}

/**
 * Extract only the `okta1_session` cookie from a raw `Cookie` header string.
 * All other cookies (analytics, third-party, etc.) are intentionally dropped
 * so the API never receives data it has no business seeing.
 */
function extractSessionCookie(rawCookie: string): string {
  return (
    rawCookie
      .split(';')
      .map((part) => part.trim())
      .find((part) => part.startsWith(`${SESSION_COOKIE_NAME}=`)) ?? ''
  );
}

export interface FetchOptions {
  /** Raw `Cookie` header forwarded from the incoming Next.js request. */
  cookie?: string;
  method?: string;
  body?: unknown;
  /** Extra headers to merge in (e.g. `Accept: text/event-stream`). */
  headers?: Record<string, string>;
  /** Forward client disconnects to FastAPI (used by the SSE proxy). */
  signal?: AbortSignal;
}

function buildInit(opts: FetchOptions): RequestInit {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(opts.headers ?? {}),
  };
  // Set after the spread so a caller-supplied header cannot override the client.
  // Header names are case-insensitive, so drop any differently-cased variant first.
  for (const key of Object.keys(headers)) {
    if (key.toLowerCase() === CLIENT_HEADER.toLowerCase()) delete headers[key];
  }
  headers[CLIENT_HEADER] = CLIENT_VALUE;
  if (opts.cookie) {
    const session = extractSessionCookie(opts.cookie);
    if (session) headers['Cookie'] = session;
  }
  return {
    method: opts.method ?? 'GET',
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    // Server-to-server calls carry auth/session state — never cache them.
    cache: 'no-store',
    signal: opts.signal,
  };
}

type ErrorFactory = (status: number, detail: string) => Error;

/**
 * JSON fetch — throws on non-2xx (via `makeError`, defaulting to `ApiError`),
 * returns the parsed body on success.
 */
export async function serverFetch<T>(
  path: string,
  opts: FetchOptions = {},
  makeError: ErrorFactory = (status, detail) => new ApiError(status, detail)
): Promise<T> {
  logApiBaseOnce();
  const res = await fetch(`${API_BASE}${path}`, buildInit(opts));
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const json = (await res.json()) as { detail?: string };
      detail = json.detail ?? detail;
    } catch {
      // ignore body parse errors
    }
    throw makeError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

/**
 * Raw fetch — returns the underlying `Response` so the caller can stream the
 * body or relay headers (`Set-Cookie`, SSE proxy). Does not throw on non-2xx.
 */
export async function serverFetchRaw(
  path: string,
  opts: FetchOptions = {}
): Promise<Response> {
  logApiBaseOnce();
  return fetch(`${API_BASE}${path}`, buildInit(opts));
}
