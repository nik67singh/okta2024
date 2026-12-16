/**
 * GET /api/auth/login?slack_link=<token>
 *
 * Calls FastAPI to get the Okta authorization URL, then issues a 302
 * redirect sending the browser directly to Okta's login page.
 *
 * `slack_link` is forwarded when present — it is the one-time token from the
 * "Connect Okta account" button in Slack, and dropping it would complete a
 * login that leaves the user still unlinked in Slack.
 *
 * `client` / `traffic_type` are forwarded when present — they name the client
 * that started the login (e.g. Studio's silent-login iframe). This route always
 * calls the BFF as `okta-one-web`, so without them the BFF could not tell the
 * login apart. The BFF validates them against its registry.
 */
import { type NextRequest, NextResponse } from 'next/server';
import { getLoginUrl } from '@/lib/apiClient';
import { setLoginBindingCookie } from '@/lib/loginBinding';
import { publicUrl } from '@/lib/publicUrl';

export async function GET(req: NextRequest): Promise<NextResponse> {
  const { searchParams } = req.nextUrl;
  const slackLink = searchParams.get('slack_link') ?? undefined;
  const client = searchParams.get('client') ?? undefined;
  const trafficType = searchParams.get('traffic_type') ?? undefined;
  try {
    const { redirect_url, browser_binding } = await getLoginUrl(slackLink, {
      client,
      trafficType,
    });
    const response = NextResponse.redirect(redirect_url);
    if (browser_binding) setLoginBindingCookie(response, browser_binding);
    return response;
  } catch (err) {
    console.error('[auth/login] Failed to get login URL from FastAPI:', err);
    const loginUrl = publicUrl('/login');
    loginUrl.searchParams.set('error', 'server_error');
    return NextResponse.redirect(loginUrl);
  }
}
