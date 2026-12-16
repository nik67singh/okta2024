/**
 * @jest-environment node
 */
import { NextRequest } from 'next/server';
import { GET, POST } from './route';
import * as client from '@/lib/apiClient';

jest.mock('@/lib/apiClient', () => {
  // Mirror the real ApiError signature from src/lib/serverFetch.ts —
  // constructor is (status, detail), not (message, status). Keep these
  // in sync if the real class changes.
  class ApiError extends Error {
    constructor(
      public status: number,
      public detail: string
    ) {
      super(`API error ${status}: ${detail}`);
      this.name = 'ApiError';
    }
  }
  return {
    postLogout: jest.fn(),
    ApiError,
  };
});

const postLogoutMock = client.postLogout as jest.Mock;

const SESSION_COOKIE = 'okta1_session';

function makeReq(method: 'GET' | 'POST' = 'POST'): NextRequest {
  return new NextRequest('http://test/api/auth/logout', {
    method,
    headers: { cookie: 'okta1_session=test' },
  });
}

interface ParsedSetCookie {
  name: string;
  value: string;
  domain: string | null;
  path: string | null;
  httpOnly: boolean;
  secure: boolean;
  sameSite: string | null;
  maxAge: string | null;
}

/**
 * Parse Set-Cookie headers and filter to ``okta1_session`` clears.
 *
 * The route emits cookies via ``res.headers.append('set-cookie', ...)``
 * (not ``res.cookies.set()``) because ``NextResponse.cookies.set`` is a
 * keyed map that dedupes by name — calling it twice for the same cookie
 * silently drops the first call. So our assertions need to look at the
 * raw HTTP headers, not the cookie state object.
 */
function clearedSessionCookies(res: Response): ParsedSetCookie[] {
  const headers = res.headers.getSetCookie();
  const parsed: ParsedSetCookie[] = [];
  for (const raw of headers) {
    const parts = raw.split(';').map((p) => p.trim());
    const [nameValue, ...rest] = parts;
    const eq = nameValue.indexOf('=');
    const name = nameValue.slice(0, eq);
    if (name !== SESSION_COOKIE) continue;
    const value = nameValue.slice(eq + 1);
    const attrMap = new Map<string, string | true>();
    for (const attr of rest) {
      const eqIdx = attr.indexOf('=');
      if (eqIdx === -1) {
        attrMap.set(attr.toLowerCase(), true);
      } else {
        attrMap.set(attr.slice(0, eqIdx).toLowerCase(), attr.slice(eqIdx + 1));
      }
    }
    parsed.push({
      name,
      value,
      domain: (attrMap.get('domain') as string | undefined) ?? null,
      path: (attrMap.get('path') as string | undefined) ?? null,
      httpOnly: attrMap.get('httponly') === true,
      secure: attrMap.get('secure') === true,
      sameSite: (attrMap.get('samesite') as string | undefined) ?? null,
      maxAge: (attrMap.get('max-age') as string | undefined) ?? null,
    });
  }
  return parsed;
}

describe('logout route — clearSessionCookie behavior', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    delete process.env.COOKIE_DOMAIN;
  });

  // ── GET handler — Server Component fallback (does not call FastAPI) ────────

  describe('GET /api/auth/logout', () => {
    it('redirects to /login', async () => {
      const res = await GET(makeReq('GET'));
      expect(res.status).toBe(307);
      expect(res.headers.get('location')).toContain('/login');
    });

    it('emits exactly one clear-cookie header when COOKIE_DOMAIN is unset', async () => {
      const res = await GET(makeReq('GET'));
      const clears = clearedSessionCookies(res);
      expect(clears).toHaveLength(1);
      expect(clears[0].domain).toBeNull();
      expect(clears[0].value).toBe('');
    });

    it('emits TWO clear-cookie headers when COOKIE_DOMAIN is set', async () => {
      process.env.COOKIE_DOMAIN = 'one.dev.atko.ai';
      const res = await GET(makeReq('GET'));
      const clears = clearedSessionCookies(res);

      expect(clears).toHaveLength(2);

      // Exactly one carries Domain, exactly one omits it
      const domains = clears.map((c) => c.domain);
      expect(domains).toContain('one.dev.atko.ai');
      expect(domains.filter((d) => d === null)).toHaveLength(1);

      // Both are clears (empty value)
      for (const c of clears) {
        expect(c.value).toBe('');
      }
    });

    it('does NOT call FastAPI', async () => {
      await GET(makeReq('GET'));
      expect(postLogoutMock).not.toHaveBeenCalled();
    });
  });

  // ── POST handler — full logout (calls FastAPI then clears cookie) ──────────

  describe('POST /api/auth/logout', () => {
    it('calls FastAPI postLogout with the request cookie header', async () => {
      postLogoutMock.mockResolvedValue({ ok: true });
      await POST(makeReq('POST'));
      expect(postLogoutMock).toHaveBeenCalledWith('okta1_session=test');
    });

    it('returns 200 with ok:true', async () => {
      postLogoutMock.mockResolvedValue({ ok: true });
      const res = await POST(makeReq('POST'));
      expect(res.status).toBe(200);
      expect(await res.json()).toEqual({ ok: true });
    });

    it('emits exactly one clear-cookie header when COOKIE_DOMAIN is unset', async () => {
      postLogoutMock.mockResolvedValue({ ok: true });
      const res = await POST(makeReq('POST'));
      const clears = clearedSessionCookies(res);
      expect(clears).toHaveLength(1);
      expect(clears[0].domain).toBeNull();
    });

    it('emits TWO clear-cookie headers when COOKIE_DOMAIN is set', async () => {
      process.env.COOKIE_DOMAIN = 'one.dev.atko.ai';
      postLogoutMock.mockResolvedValue({ ok: true });
      const res = await POST(makeReq('POST'));
      const clears = clearedSessionCookies(res);

      expect(clears).toHaveLength(2);
      const domains = clears.map((c) => c.domain);
      expect(domains).toContain('one.dev.atko.ai');
      expect(domains.filter((d) => d === null)).toHaveLength(1);
    });

    it('still clears the cookie when FastAPI returns a non-401 ApiError', async () => {
      postLogoutMock.mockRejectedValue(new client.ApiError(500, 'upstream'));
      const res = await POST(makeReq('POST'));
      // Still returns 200 + clears cookie — stale cookie is worse than
      // incomplete server-side cleanup (per the route's docstring).
      expect(res.status).toBe(200);
      expect(clearedSessionCookies(res)).toHaveLength(1);
    });

    it('still clears the cookie when FastAPI returns 401', async () => {
      postLogoutMock.mockRejectedValue(
        new client.ApiError(401, 'unauthenticated')
      );
      const res = await POST(makeReq('POST'));
      expect(res.status).toBe(200);
      expect(clearedSessionCookies(res)).toHaveLength(1);
    });

    it('clear-cookie headers carry the defense-in-depth attributes', async () => {
      process.env.COOKIE_DOMAIN = 'one.dev.atko.ai';
      postLogoutMock.mockResolvedValue({ ok: true });
      const res = await POST(makeReq('POST'));
      const clears = clearedSessionCookies(res);

      for (const c of clears) {
        expect(c.httpOnly).toBe(true);
        expect(c.secure).toBe(true);
        expect(c.sameSite).toBe('Lax');
        expect(c.path).toBe('/');
        expect(c.maxAge).toBe('0');
      }
    });
  });
});
