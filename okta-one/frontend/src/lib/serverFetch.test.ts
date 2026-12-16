/**
 * @jest-environment node
 *
 * Guards the shared server-side HTTP layer that `apiClient` and
 * `langgraphClient` are built on. Covers cookie filtering (only `okta1_session`
 * leaves Next.js), no-store caching, JSON vs raw modes, error mapping, the
 * pluggable error factory, and signal pass-through.
 */
import { serverFetch, serverFetchRaw, ApiError } from './serverFetch';

const fetchMock = jest.fn();

function jsonRes(body: unknown, status = 200, statusText = 'OK'): Response {
  return new Response(JSON.stringify(body), {
    status,
    statusText,
    headers: { 'content-type': 'application/json' },
  });
}

/** The RequestInit the implementation handed to `fetch`. */
function lastInit(): RequestInit {
  return fetchMock.mock.calls.at(-1)![1] as RequestInit;
}
function lastHeaders(): Record<string, string> {
  return lastInit().headers as Record<string, string>;
}

beforeEach(() => {
  fetchMock.mockReset();
  global.fetch = fetchMock as unknown as typeof fetch;
});

describe('serverFetch', () => {
  it('returns the parsed JSON body on 2xx and targets API_BASE + path', async () => {
    fetchMock.mockResolvedValue(jsonRes({ ok: true }));
    await expect(serverFetch('/api/v1/thing')).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/api/v1/thing',
      expect.any(Object)
    );
  });

  it('defaults to GET, JSON content-type, and never caches', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    await serverFetch('/x');
    const init = lastInit();
    expect(init.method).toBe('GET');
    expect(init.cache).toBe('no-store');
    expect(lastHeaders()['Content-Type']).toBe('application/json');
  });

  it('forwards ONLY the okta1_session cookie, dropping all others', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    await serverFetch('/x', {
      cookie: 'analytics=zzz; okta1_session=abc123; tracker=99',
    });
    expect(lastHeaders()['Cookie']).toBe('okta1_session=abc123');
  });

  it('omits the Cookie header when no session cookie is present', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    await serverFetch('/x', { cookie: 'analytics=zzz' });
    expect(lastHeaders()['Cookie']).toBeUndefined();
  });

  it('serializes the body and applies the method', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    await serverFetch('/x', { method: 'POST', body: { a: 1 } });
    const init = lastInit();
    expect(init.method).toBe('POST');
    expect(init.body).toBe(JSON.stringify({ a: 1 }));
  });

  it('merges extra headers without dropping content-type', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    await serverFetch('/x', { headers: { Accept: 'text/event-stream' } });
    const headers = lastHeaders();
    expect(headers['Accept']).toBe('text/event-stream');
    expect(headers['Content-Type']).toBe('application/json');
  });

  it('tags every request with X-Okta-One-Client: okta-one-web and no traffic header', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    await serverFetch('/x');
    expect(lastHeaders()['X-Okta-One-Client']).toBe('okta-one-web');
    expect(lastHeaders()['X-Okta-One-Traffic']).toBeUndefined();
  });

  it('does not let opts.headers override the client tag (any casing)', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    await serverFetch('/x', {
      headers: {
        'X-Okta-One-Client': 'studio-web',
        'x-okta-one-client': 'okta-one-cli',
        Accept: 'text/event-stream',
      },
    });
    const headers = lastHeaders();
    expect(headers['X-Okta-One-Client']).toBe('okta-one-web');
    expect(headers['x-okta-one-client']).toBeUndefined();
    expect(headers['Accept']).toBe('text/event-stream');
  });

  it('passes an abort signal straight through', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    const controller = new AbortController();
    await serverFetch('/x', { signal: controller.signal });
    expect(lastInit().signal).toBe(controller.signal);
  });

  it('throws ApiError with the upstream status + detail on non-2xx', async () => {
    fetchMock.mockResolvedValue(jsonRes({ detail: 'not_authenticated' }, 401));
    try {
      await serverFetch('/x');
      throw new Error('expected serverFetch to reject');
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      expect((err as ApiError).status).toBe(401);
      expect((err as ApiError).detail).toBe('not_authenticated');
    }
  });

  it('falls back to statusText when the error body has no detail', async () => {
    fetchMock.mockResolvedValue(
      new Response('boom', { status: 500, statusText: 'Server Error' })
    );
    await expect(serverFetch('/x')).rejects.toMatchObject({
      status: 500,
      detail: 'Server Error',
    });
  });

  it('uses a custom error factory when provided', async () => {
    fetchMock.mockResolvedValue(jsonRes({ detail: 'nope' }, 404));
    class CustomError extends Error {
      constructor(public status: number) {
        super('custom');
      }
    }
    await expect(
      serverFetch('/x', {}, (status) => new CustomError(status))
    ).rejects.toBeInstanceOf(CustomError);
  });
});

describe('serverFetchRaw', () => {
  it('returns the raw Response and does NOT throw on non-2xx', async () => {
    const upstream = jsonRes({ detail: 'bad' }, 502);
    fetchMock.mockResolvedValue(upstream);
    const res = await serverFetchRaw('/x');
    expect(res.status).toBe(502);
    expect(res).toBe(upstream);
  });

  it('tags raw requests with the client header too', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    await serverFetchRaw('/stream', {
      headers: { 'X-Okta-One-Client': 'bogus' },
    });
    expect(lastHeaders()['X-Okta-One-Client']).toBe('okta-one-web');
  });

  it('still forwards the session cookie and method/body', async () => {
    fetchMock.mockResolvedValue(jsonRes({}));
    await serverFetchRaw('/stream', {
      method: 'POST',
      cookie: 'okta1_session=s',
      body: { message: 'hi' },
    });
    const init = lastInit();
    expect(init.method).toBe('POST');
    expect(init.body).toBe(JSON.stringify({ message: 'hi' }));
    expect((init.headers as Record<string, string>)['Cookie']).toBe(
      'okta1_session=s'
    );
  });
});
