/**
 * @jest-environment node
 *
 * After consolidating onto `serverFetch`, `apiClient` must keep re-exporting the
 * SAME `ApiError` class (BFF routes/layout branch on `instanceof ApiError`).
 */
import { getLoginUrl, getMe, getThreadInterrupt, ApiError } from './apiClient';
import { ApiError as SharedApiError } from './serverFetch';

const fetchMock = jest.fn();

beforeEach(() => {
  fetchMock.mockReset();
  global.fetch = fetchMock as unknown as typeof fetch;
});

describe('apiClient', () => {
  it('re-exports the shared ApiError class (identity preserved)', () => {
    expect(ApiError).toBe(SharedApiError);
  });

  it('resolves the parsed user on success', async () => {
    const me = { user: { email: 'a@b.com', name: 'A' } };
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify(me), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      })
    );
    await expect(getMe('okta1_session=s')).resolves.toEqual(me);
  });

  it('throws ApiError with status + detail on non-2xx', async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ detail: 'forbidden' }), {
        status: 403,
        headers: { 'content-type': 'application/json' },
      })
    );
    try {
      await getMe('okta1_session=s');
      throw new Error('expected getMe to reject');
    } catch (err) {
      expect(err).toBeInstanceOf(ApiError);
      expect((err as ApiError).status).toBe(403);
      expect((err as ApiError).detail).toBe('forbidden');
    }
  });

  describe('getThreadInterrupt', () => {
    it('returns the interrupt payload when the thread is paused', async () => {
      const payload = {
        type: 'tool_approval',
        prompt: 'Approve calling prepare_hr_case?',
        decisions: ['approve', 'reject'],
        tool_name: 'prepare_hr_case',
      };
      fetchMock.mockResolvedValue(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      );
      await expect(
        getThreadInterrupt('okta1_session=s', 't1')
      ).resolves.toEqual(payload);
      const [url] = fetchMock.mock.calls[0];
      expect(url).toContain('/api/v2/langgraph/threads/t1/interrupt');
    });

    it('returns null on 200 with a null body (thread is not paused)', async () => {
      fetchMock.mockResolvedValue(
        new Response('null', {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      );
      await expect(
        getThreadInterrupt('okta1_session=s', 't1')
      ).resolves.toBeNull();
    });

    it('returns null on 404 from an older backend', async () => {
      fetchMock.mockResolvedValue(
        new Response(JSON.stringify({ detail: 'Thread is not paused' }), {
          status: 404,
          headers: { 'content-type': 'application/json' },
        })
      );
      await expect(
        getThreadInterrupt('okta1_session=s', 't1')
      ).resolves.toBeNull();
    });

    it('rethrows non-404 errors so callers can decide how to handle them', async () => {
      fetchMock.mockResolvedValue(
        new Response(JSON.stringify({ detail: 'forbidden' }), {
          status: 403,
          headers: { 'content-type': 'application/json' },
        })
      );
      await expect(
        getThreadInterrupt('okta1_session=s', 't1')
      ).rejects.toBeInstanceOf(ApiError);
    });
  });

  describe('getLoginUrl', () => {
    function mockLoginResponse(): void {
      fetchMock.mockResolvedValue(
        new Response(
          JSON.stringify({ redirect_url: 'https://okta/authorize' }),
          {
            status: 200,
            headers: { 'content-type': 'application/json' },
          }
        )
      );
    }
    function requestedUrl(): URL {
      return new URL(String(fetchMock.mock.calls[0][0]), 'http://bff');
    }

    it('sends no query when nothing is passed', async () => {
      mockLoginResponse();
      await getLoginUrl();
      expect(requestedUrl().search).toBe('');
    });

    it('keeps forwarding the slack link', async () => {
      mockLoginResponse();
      await getLoginUrl('tok 1');
      expect(requestedUrl().searchParams.get('slack_link')).toBe('tok 1');
    });

    it('forwards the client tags of the client that started the login', async () => {
      mockLoginResponse();
      await getLoginUrl(undefined, {
        client: 'studio-web',
        trafficType: 'organic_testers',
      });
      const { searchParams } = requestedUrl();
      expect(searchParams.get('client')).toBe('studio-web');
      expect(searchParams.get('traffic_type')).toBe('organic_testers');
      expect(searchParams.has('slack_link')).toBe(false);
    });
  });
});
