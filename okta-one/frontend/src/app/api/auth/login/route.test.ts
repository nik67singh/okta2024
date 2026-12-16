/**
 * @jest-environment node
 */
import { NextRequest } from 'next/server';
import { GET } from './route';
import * as apiClient from '@/lib/apiClient';

jest.mock('@/lib/apiClient', () => ({
  getLoginUrl: jest.fn(),
}));

const getLoginUrlMock = apiClient.getLoginUrl as jest.Mock;

function makeReq(query = ''): NextRequest {
  return new NextRequest(`http://test/api/auth/login${query}`);
}

describe('GET /api/auth/login', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    getLoginUrlMock.mockResolvedValue({
      redirect_url: 'https://okta.example/authorize',
    });
  });

  it('redirects the browser to the Okta authorization URL', async () => {
    const res = await GET(makeReq());

    expect(res.status).toBe(307);
    expect(res.headers.get('location')).toBe('https://okta.example/authorize');
    // No binding from FastAPI (e.g. the CLI flow) means no cookie.
    expect(res.headers.getSetCookie()).toEqual([]);
  });

  it('sets the login-binding cookie when FastAPI returns a binding', async () => {
    getLoginUrlMock.mockResolvedValue({
      redirect_url: 'https://okta.example/authorize',
      browser_binding: 'secret-1',
    });

    const res = await GET(makeReq());

    const cookie = res.headers
      .getSetCookie()
      .find((c) => c.startsWith('okta1_login_binding='));
    expect(cookie).toContain('okta1_login_binding=secret-1');
    expect(cookie).toMatch(/HttpOnly/i);
    expect(cookie).toMatch(/Secure/i);
    expect(cookie).toMatch(/SameSite=none/i);
    expect(cookie).toMatch(/Path=\/api\/auth\/callback/);
    expect(cookie).toMatch(/Max-Age=600/i);
  });

  it('forwards no tags when the request carries none', async () => {
    await GET(makeReq());

    expect(getLoginUrlMock).toHaveBeenCalledWith(undefined, {
      client: undefined,
      trafficType: undefined,
    });
  });

  it('forwards the slack link', async () => {
    await GET(makeReq('?slack_link=tok'));

    expect(getLoginUrlMock).toHaveBeenCalledWith('tok', {
      client: undefined,
      trafficType: undefined,
    });
  });

  it('forwards the client tags of the client that started the login', async () => {
    await GET(
      makeReq('?prompt=none&client=studio-web&traffic_type=organic_testers')
    );

    expect(getLoginUrlMock).toHaveBeenCalledWith(undefined, {
      client: 'studio-web',
      trafficType: 'organic_testers',
    });
  });

  it('redirects to /login?error=server_error when the BFF call fails', async () => {
    getLoginUrlMock.mockRejectedValue(new Error('boom'));
    const spy = jest
      .spyOn(console, 'error')
      .mockImplementation(() => undefined);

    const res = await GET(makeReq());

    expect(res.headers.get('location')).toContain('/login?error=server_error');
    spy.mockRestore();
  });
});
