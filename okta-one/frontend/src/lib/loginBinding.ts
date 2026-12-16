import type { NextResponse } from 'next/server';

export const LOGIN_BINDING_COOKIE = 'okta1_login_binding';

// SameSite=None: the callback can be reached from Studio's silent-login iframe,
// where a Lax cookie is not sent. The value is a random pre-login secret.
const COOKIE_BASE = {
  name: LOGIN_BINDING_COOKIE,
  httpOnly: true,
  secure: true,
  sameSite: 'none' as const,
  path: '/api/auth/callback',
};

const COOKIE_MAX_AGE_SECONDS = 600;

export function setLoginBindingCookie(res: NextResponse, value: string): void {
  res.cookies.set({
    ...COOKIE_BASE,
    value,
    maxAge: COOKIE_MAX_AGE_SECONDS,
  });
}

export function clearLoginBindingCookie(res: NextResponse): void {
  res.cookies.set({ ...COOKIE_BASE, value: '', maxAge: 0 });
}
