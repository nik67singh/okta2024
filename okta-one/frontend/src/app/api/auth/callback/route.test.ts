/**
 * @jest-environment node
 */
import { NextRequest } from 'next/server';
import { GET } from './route';
import * as apiClient from '@/lib/apiClient';

jest.mock('@/lib/apiClient', () => ({
  callCallbackRaw: jest.fn(),
}));

const callCallbackRawMock = apiClient.callCallbackRaw as jest.Mock;

function makeReq(query: string, binding?: string): NextRequest {
  return new NextRequest(`http://test/api/auth/callback${query}`, {
    headers: binding ? { cookie: `okta1_login_binding=${binding}` } : {},
  });
}

function bindingSetCookie(res: Response): string | undefined {
  return res.headers
    .getSetCookie()
    .find((c) => c.startsWith('okta1_login_binding='));
}

describe('GET /api/auth/callback', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  // ── Silent (prompt=none) failure — Okta reports `error`, no `code` ─────────

  it('responds 200 with ok:false when Okta reports an error and never calls FastAPI', async () => {
    const res = await GET(
      makeReq('?error=login_required&state=abc', 'secret-1')
    );

    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: false, error: 'login_required' });
    expect(callCallbackRawMock).not.toHaveBeenCalled();
    expect(bindingSetCookie(res)).toBeUndefined();
  });

  it('does not redirect to /login for a silent failure', async () => {
    const res = await GET(makeReq('?error=interaction_required'));
    expect(res.headers.get('location')).toBeNull();
  });

  // ── Missing params without an `error` — the real broken-request case ───────

  it('redirects to /login?error=missing_params when code/state are absent and no error param is present', async () => {
    const res = await GET(makeReq(''));
    expect(res.status).toBe(307);
    expect(res.headers.get('location')).toContain(
      '/login?error=missing_params'
    );
    expect(callCallbackRawMock).not.toHaveBeenCalled();
  });

  // ── Happy path still works ───────────────────────────────────────────────

  it('forwards Set-Cookie and redirects to the dashboard on success', async () => {
    const headers = new Headers();
    headers.append('set-cookie', 'okta1_session=abc; Path=/');
    callCallbackRawMock.mockResolvedValue({
      ok: true,
      headers,
      json: async () => ({
        redirect_url: 'http://internal/',
        external_redirect_url: null,
      }),
    });

    const res = await GET(makeReq('?code=abc&state=xyz', 'secret-1'));

    expect(callCallbackRawMock).toHaveBeenCalledWith('abc', 'xyz', 'secret-1');
    expect(res.status).toBe(307);
    expect(res.headers.getSetCookie()).toContain('okta1_session=abc; Path=/');
    // The binding is single-use: cleared once the callback has run.
    expect(bindingSetCookie(res)).toMatch(/Max-Age=0/i);
  });

  // ── Login binding cookie ─────────────────────────────────────────────────

  it('leaves the binding cookie alone when FastAPI rejects the callback', async () => {
    // Login A's callback arrives carrying login B's binding (B replaced the
    // fixed-name cookie). FastAPI rightly rejects it, but the cookie is B's
    // and must survive so B's own callback can still succeed.
    callCallbackRawMock.mockResolvedValueOnce({
      ok: false,
      status: 400,
      headers: new Headers(),
      json: async () => ({ detail: 'Login was not started in this browser' }),
    });
    const spy = jest
      .spyOn(console, 'error')
      .mockImplementation(() => undefined);

    const rejected = await GET(makeReq('?code=a&state=state-a', 'binding-b'));

    expect(callCallbackRawMock).toHaveBeenLastCalledWith(
      'a',
      'state-a',
      'binding-b'
    );
    expect(rejected.headers.get('location')).toContain('/login?error=');
    expect(bindingSetCookie(rejected)).toBeUndefined();

    callCallbackRawMock.mockResolvedValueOnce({
      ok: true,
      headers: new Headers(),
      json: async () => ({ redirect_url: 'http://internal/' }),
    });

    const accepted = await GET(makeReq('?code=b&state=state-b', 'binding-b'));

    expect(callCallbackRawMock).toHaveBeenLastCalledWith(
      'b',
      'state-b',
      'binding-b'
    );
    expect(accepted.status).toBe(307);
    expect(bindingSetCookie(accepted)).toMatch(/Max-Age=0/i);
    spy.mockRestore();
  });

  it('sets a fresh binding cookie when redirecting to the agent leg', async () => {
    callCallbackRawMock.mockResolvedValue({
      ok: true,
      headers: new Headers(),
      json: async () => ({
        redirect_url: 'http://internal/',
        external_redirect_url: 'https://okta.example/agent-authorize',
        browser_binding: 'secret-2',
      }),
    });

    const res = await GET(makeReq('?code=abc&state=xyz', 'secret-1'));

    expect(bindingSetCookie(res)).toContain('okta1_login_binding=secret-2');
  });
});
