/**
 * Typed client-side fetch for our own Next.js BFF routes (browser → `/api/*`).
 *
 * This is the browser-side counterpart to `serverFetch.ts` (which runs on the
 * server and talks to FastAPI). It exists so client components get real return
 * types instead of `any` from `res.json()`.
 *
 * Throws `ApiFetchError` on a non-2xx response so callers have a single failure
 * path. Callers that intentionally tolerate failures (e.g. a poll-and-retry
 * loop) should wrap the call in try/catch.
 */
export class ApiFetchError extends Error {
  constructor(
    public readonly status: number,
    message?: string
  ) {
    super(message ?? `Request failed with status ${status}`);
    this.name = 'ApiFetchError';
  }
}

export async function apiFetch<T>(
  path: string,
  init?: RequestInit
): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    throw new ApiFetchError(res.status);
  }
  return res.json() as Promise<T>;
}
