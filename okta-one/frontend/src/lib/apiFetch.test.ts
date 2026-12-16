/**
 * Guards the typed client fetch wrapper: it returns parsed JSON as the declared
 * type on success, forwards request options, and throws a typed ApiFetchError
 * (carrying the HTTP status) on any non-2xx response so callers have one clear
 * failure path.
 */
import { apiFetch, ApiFetchError } from './apiFetch';

describe('apiFetch', () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  it('returns parsed JSON on a 2xx response', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        recents: [{ id: 'a', label: 'Hi' }],
        hasMore: true,
      }),
    }) as unknown as typeof fetch;

    const data = await apiFetch<RecentsResponse>('/api/recents');

    expect(data.hasMore).toBe(true);
    expect(data.recents[0].id).toBe('a');
  });

  it('forwards path and init to fetch', async () => {
    const fetchMock = jest.fn().mockResolvedValue({
      ok: true,
      json: async () => ({}),
    });
    global.fetch = fetchMock as unknown as typeof fetch;

    const init = { method: 'POST', body: '{}' };
    await apiFetch('/api/thing', init);

    expect(fetchMock).toHaveBeenCalledWith('/api/thing', init);
  });

  it('throws ApiFetchError with the status on a non-2xx response', async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 502,
      json: async () => ({}),
    }) as unknown as typeof fetch;

    await expect(apiFetch('/api/recents')).rejects.toMatchObject({
      name: 'ApiFetchError',
      status: 502,
    });
    await expect(apiFetch('/api/recents')).rejects.toBeInstanceOf(
      ApiFetchError
    );
  });
});
