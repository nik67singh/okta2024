import { renderHook, waitFor } from '@testing-library/react';
import { useServiceNowTickets } from './useServiceNowTickets';

const UNABLE_TO_LOAD_MESSAGE =
  'Unable to load tickets. Make sure ServiceNow is connected.';

function mockFetch(response: unknown, ok = true) {
  global.fetch = jest.fn().mockResolvedValue({
    ok,
    json: async () => response,
  }) as unknown as typeof fetch;
}

describe('useServiceNowTickets', () => {
  afterEach(() => {
    jest.restoreAllMocks();
  });

  it('starts in a loading state', () => {
    mockFetch({ tickets: [] });

    const { result } = renderHook(() => useServiceNowTickets());

    expect(result.current.isLoading).toBe(true);
    expect(result.current.tickets).toEqual([]);
    expect(result.current.errorMessage).toBeUndefined();
  });

  it('returns tickets once the fetch resolves', async () => {
    const tickets: ServiceNowTicket[] = [
      {
        id: 'INC1',
        number: 'INC1',
        short_description: 'Test ticket',
        description: '',
        status: 'Open',
        created_at: '2026-07-15T09:00:00.000Z',
        url: 'https://example.service-now.com',
        domain: 'IT',
      },
    ];
    mockFetch({ tickets });

    const { result } = renderHook(() => useServiceNowTickets());

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.tickets).toEqual(tickets);
    expect(result.current.errorMessage).toBeUndefined();
  });

  it('sets an error message when ServiceNow is not linked', async () => {
    mockFetch({ tickets: [], notLinked: true });

    const { result } = renderHook(() => useServiceNowTickets());

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.tickets).toEqual([]);
    expect(result.current.errorMessage).toBe(UNABLE_TO_LOAD_MESSAGE);
  });

  it('sets an error message when the API responds with a server error', async () => {
    mockFetch({ tickets: [], error: true }, false);

    const { result } = renderHook(() => useServiceNowTickets());

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.errorMessage).toBe(UNABLE_TO_LOAD_MESSAGE);
  });

  it('sets an error message when the request itself fails', async () => {
    global.fetch = jest
      .fn()
      .mockRejectedValue(new Error('network error')) as unknown as typeof fetch;

    const { result } = renderHook(() => useServiceNowTickets());

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.tickets).toEqual([]);
    expect(result.current.errorMessage).toBe(UNABLE_TO_LOAD_MESSAGE);
  });
});
