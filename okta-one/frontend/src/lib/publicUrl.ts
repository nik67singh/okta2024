/**
 * Trusted public origin helpers for server-side redirects.
 *
 * Behind the ALB, `req.url` / `req.nextUrl.origin` resolve to the pod's
 * internal hostname (e.g. `https://okta-one-frontend-<hash>:3000`) because
 * the upstream proxy doesn't preserve the original Host header in a way
 * Next.js trusts when computing `nextUrl`. Issuing a redirect built from
 * that origin sends the browser to an unreachable internal URL.
 *
 * To stay safe, every server-side redirect to the browser must use the
 * configured public base URL — `NEXT_PUBLIC_BASE_URL` — instead of anything
 * derived from the incoming request.
 */

const FALLBACK_BASE_URL = 'http://localhost:3000';

export function getPublicOrigin(): string {
  const raw = process.env.NEXT_PUBLIC_BASE_URL ?? FALLBACK_BASE_URL;
  try {
    return new URL(raw).origin;
  } catch {
    return new URL(FALLBACK_BASE_URL).origin;
  }
}

export function publicUrl(pathAndQuery: string): URL {
  const origin = getPublicOrigin();
  const path = pathAndQuery.startsWith('/') ? pathAndQuery : `/${pathAndQuery}`;
  return new URL(path, origin);
}
