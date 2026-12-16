/**
 * @jest-environment node
 */
import { NextRequest } from 'next/server';
import { GET } from './route';
import * as client from '@/lib/langgraphClient';

jest.mock('@/lib/langgraphClient', () => {
  const actual = jest.requireActual('@/lib/langgraphClient');
  return {
    ...actual,
    searchThreadsApi: jest.fn(),
  };
});

const searchMock = client.searchThreadsApi as jest.Mock;

const makeReq = (qs: string) =>
  new NextRequest(`http://test/api/langgraph/threads/search${qs}`, {
    headers: { cookie: 'okta1_session=test' },
  });

describe('GET /api/langgraph/threads/search', () => {
  beforeEach(() => jest.clearAllMocks());

  it('proxies the query with the session cookie', async () => {
    const payload = {
      results: [
        {
          thread_id: 't1',
          title: 'VPN',
          snippet: 'reconnect',
          updated_at: '2026-10-15T00:00:00Z',
        },
      ],
      total: 1,
    };
    searchMock.mockResolvedValue(payload);
    const res = await GET(makeReq('?q=vpn&limit=5&offset=10'));
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual(payload);
    expect(searchMock).toHaveBeenCalledWith('okta1_session=test', 'vpn', 5, 10);
  });

  it('clamps limit and offset to the backend bounds', async () => {
    searchMock.mockResolvedValue({ results: [], total: 0 });
    await GET(makeReq('?q=vpn&limit=999&offset=-4'));
    expect(searchMock).toHaveBeenCalledWith('okta1_session=test', 'vpn', 50, 0);
  });

  it('passes upstream API errors through with their status', async () => {
    searchMock.mockRejectedValue(new client.LangGraphApiError(422, 'bad q'));
    const res = await GET(makeReq('?q='));
    expect(res.status).toBe(422);
    expect(await res.json()).toEqual({ error: 'bad q' });
  });

  it('returns 502 on unexpected errors', async () => {
    jest.spyOn(console, 'error').mockImplementation(() => {});
    searchMock.mockRejectedValue(new Error('boom'));
    const res = await GET(makeReq('?q=vpn'));
    expect(res.status).toBe(502);
  });
});
