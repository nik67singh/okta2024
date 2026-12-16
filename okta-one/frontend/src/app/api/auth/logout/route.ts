/**
 * Local-only logout.
 *
 * Calls FastAPI to revoke Redis tokens and destroy the session, then clears
 * the okta1_session cookie in the browser. The Okta SSO session on the Okta
 * org is intentionally NOT terminated — other apps the user has signed into
 * via the same Okta org keep their sessions. Re-login to this app is still
 * guarded by `prompt=login` on the authorize URL.
 */
import { type NextRequest, NextResponse } from 'next/server';
import { postLogout, ApiError } from '@/lib/apiClient';
import { publicUrl } from '@/lib/publicUrl';

const SESSION_COOKIE = 'okta1_session';

/**
 * Clear the session cookie on the response.
 *
 * When the api issues the cookie with a Domain attribute (controlled by
 * the COOKIE_DOMAIN setting on the api side, mirrored here so the frontend
 * can also reach the same browser-side cookie), we MUST emit two clear
 * headers — one with Domain (matches the domain-scoped cookie) and one
 * without (matches any legacy host-only cookie from before the migration).
 * Browsers treat "same name, different attribute set" as different cookies,
 * so a single host-only clear silently no-ops against a domain-scoped
 * cookie and leaves it in place. The leftover cookie causes a frontend
 * /login ↔ /logout redirect loop because middleware keeps seeing it.
 *
 * We use ``res.headers.append('set-cookie', ...)`` directly rather than
 * ``res.cookies.set(...)`` because ``NextResponse.cookies.set()`` is a
 * keyed map that deduplicates by cookie name — calling it twice with the
 * same name (different Domain) overwrites the first call and only the
 * second Set-Cookie ends up on the wire. Appending raw headers bypasses
 * the dedup so both clears reach the browser.
 *
 * Mirrors the api-side fix in api/src/app/services/session.py.
 */
function clearSessionCookie(res: NextResponse): void {
  const baseAttrs = 'Max-Age=0; Path=/; HttpOnly; Secure; SameSite=Lax';

  // Host-only clear — catches any legacy cookie from before COOKIE_DOMAIN
  // was added on the api side.
  res.headers.append('set-cookie', `${SESSION_COOKIE}=; ${baseAttrs}`);

  // Domain-scoped clear — matches the cookie the api currently issues.
  const cookieDomain = process.env.COOKIE_DOMAIN;
  if (cookieDomain) {
    res.headers.append(
      'set-cookie',
      `${SESSION_COOKIE}=; ${baseAttrs}; Domain=${cookieDomain}`
    );
  }
}

/**
 * GET /api/auth/logout
 *
 * Used when a Server Component needs to clear the session cookie and send
 * the user to /login (Server Components can only issue GET redirects).
 * Does not call FastAPI — just expires the cookie on the browser.
 */
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export async function GET(_req: NextRequest): Promise<NextResponse> {
  const response = NextResponse.redirect(publicUrl('/login'));
  clearSessionCookie(response);
  return response;
}

export async function POST(req: NextRequest): Promise<NextResponse> {
  const cookie = req.headers.get('cookie') ?? '';

  try {
    await postLogout(cookie);
  } catch (err) {
    // Even if FastAPI errors, we still clear the cookie on the browser —
    // a stale cookie is worse than an incomplete server-side cleanup.
    if (err instanceof ApiError && err.status !== 401) {
      console.error('[auth/logout] FastAPI error:', err.message);
    }
  }

  const response = NextResponse.json({ ok: true });
  clearSessionCookie(response);
  return response;
}
