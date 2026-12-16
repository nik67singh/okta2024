/**
 * GET /api/auth/callback?code=&state=
 *
 * Okta redirects the browser here after login.
 *
 * Flow:
 *   1. Extract `code` + `state` from query params.
 *   2. Forward them to FastAPI /api/v1/auth/callback over the internal network.
 *   3. FastAPI validates state, exchanges the code, runs token exchange,
 *      creates a Redis session, and responds with Set-Cookie + redirect_url.
 *   4. This route copies the Set-Cookie header from FastAPI onto our response
 *      and redirects the browser to the frontend dashboard.
 *
 * The browser never speaks directly to FastAPI — it only sees this Next.js URL.
 * In production the Okta app's redirect URI points here, not to FastAPI.
 *
 * A `prompt=none` (silent) login attempt that fails arrives here as
 * `?error=...` with no `code` — handled separately, see below.
 *
 * The login-binding cookie set by /api/auth/login is forwarded to FastAPI as
 * `X-Login-Binding` to prove this browser started the login. It is cleared only
 * once FastAPI has accepted it, and replaced by a fresh binding after leg 1 for
 * the agent leg. Every other exit leaves it alone: the cookie has one fixed name,
 * so on a rejected or unvalidated callback it may belong to a newer login started
 * in this browser, and deleting it would fail that login too. A stale one expires
 * on its own after 10 minutes and is overwritten by the next login.
 */
import { type NextRequest, NextResponse } from 'next/server';
import { callCallbackRaw } from '@/lib/apiClient';
import {
  LOGIN_BINDING_COOKIE,
  clearLoginBindingCookie,
  setLoginBindingCookie,
} from '@/lib/loginBinding';
import { getPublicOrigin, publicUrl } from '@/lib/publicUrl';
import { toSafeNavigationUrl } from '@/lib/safeNavigationUrl';

export async function GET(req: NextRequest): Promise<NextResponse> {
  const { searchParams } = req.nextUrl;
  const code = searchParams.get('code');
  const state = searchParams.get('state');
  const oktaError = searchParams.get('error');
  const binding = req.cookies.get(LOGIN_BINDING_COOKIE)?.value;

  // Okta sends `error` instead of `code` when a `prompt=none` silent attempt
  // (e.g. login_required, interaction_required) fails — a real, expected
  // outcome, not a broken request. A hidden-iframe caller has no login page
  // to redirect to, so this responds in place rather than redirecting.
  if (oktaError) {
    return NextResponse.json({ ok: false, error: oktaError }, { status: 200 });
  }

  // Okta always sends both when it isn't reporting `error`; missing params
  // means something is wrong.
  if (!code || !state) {
    return NextResponse.redirect(publicUrl('/login?error=missing_params'));
  }

  let fastapiRes: Response;
  try {
    fastapiRes = await callCallbackRaw(code, state, binding);
  } catch (err) {
    console.error('[auth/callback] Network error calling FastAPI:', err);
    return NextResponse.redirect(publicUrl('/login?error=server_error'));
  }

  if (!fastapiRes.ok) {
    let detail = 'auth_failed';
    try {
      const body = (await fastapiRes.json()) as { detail?: string };
      detail = encodeURIComponent(body.detail ?? detail);
    } catch {
      // ignore
    }
    console.error(`[auth/callback] FastAPI returned ${fastapiRes.status}`);
    return NextResponse.redirect(publicUrl(`/login?error=${detail}`));
  }

  const data = (await fastapiRes.json()) as {
    redirect_url: string;
    external_redirect_url?: string | null;
    browser_binding?: string | null;
  };

  const externalRedirect = toSafeNavigationUrl(data.external_redirect_url);
  const destination =
    externalRedirect ??
    (() => {
      try {
        const parsed = new URL(data.redirect_url);
        const pathAndQuery = `${parsed.pathname}${parsed.search}`;
        return publicUrl(pathAndQuery || '/').toString();
      } catch {
        return `${getPublicOrigin()}/`;
      }
    })();

  // FastAPI accepted the binding, so this cookie belongs to this login.
  const response = NextResponse.redirect(destination);
  if (externalRedirect && data.browser_binding) {
    setLoginBindingCookie(response, data.browser_binding);
  } else {
    clearLoginBindingCookie(response);
  }

  // ── Forward all Set-Cookie headers from FastAPI to the browser ──────
  // FastAPI sets the okta1_session cookie; we must relay every Set-Cookie
  // header or the browser (which never spoke directly to FastAPI) won't
  // receive them. headers.get() only returns the first value, so we use
  // getSetCookie() which returns all of them as an array.
  for (const cookie of fastapiRes.headers.getSetCookie()) {
    if (cookie) response.headers.append('set-cookie', cookie);
  }

  return response;
}
