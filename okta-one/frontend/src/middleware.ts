/**
 * Next.js Edge Middleware — route protection
 *
 * Runs on every request BEFORE any page or API route renders.
 * If the okta1_session cookie is absent, unauthenticated users are
 * redirected to /login immediately — they never see a flash of protected UI.
 *
 * Public routes (login page, auth API routes, static assets) are always
 * allowed through without a cookie check.
 */
import { type NextRequest, NextResponse } from 'next/server';
import { publicUrl } from '@/lib/publicUrl';

/** Routes that are always public — no session cookie required. */
const PUBLIC_PATHS = [
  '/login',
  '/api/auth/login',
  '/api/auth/callback',
  '/api/auth/logout',
  // All FastAPI routes — FastAPI has its own auth middleware
  '/api/v1',
  // Next.js internals
  '/_next',
  '/favicon.svg',
];

const COOKIE_NAME = 'okta1_session';

export function middleware(req: NextRequest): NextResponse {
  const { pathname } = req.nextUrl;
  const sessionCookie = req.cookies.get(COOKIE_NAME);

  // If already authenticated and trying to reach /login, redirect to dashboard
  if (pathname === '/login' || pathname.startsWith('/login/')) {
    if (sessionCookie?.value) {
      return NextResponse.redirect(publicUrl('/'));
    }
    return NextResponse.next();
  }

  // Allow all other public paths through unconditionally
  const isPublic = PUBLIC_PATHS.some(
    (p) => pathname === p || pathname.startsWith(`${p}/`)
  );
  if (isPublic) {
    return NextResponse.next();
  }

  // Check for the session cookie (presence only — HMAC verification happens
  // inside FastAPI when the cookie is actually used)
  if (!sessionCookie?.value) {
    const loginUrl = publicUrl('/login');
    // Preserve the intended destination so we can redirect after login
    loginUrl.searchParams.set('next', pathname);
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  /*
   * Match all routes except:
   *   - Next.js static file serving (_next/static, _next/image)
   *   - public folder files (images, fonts, etc.)
   */
  matcher: [
    '/((?!_next/static|_next/image|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico|woff2?)$).*)',
  ],
};
