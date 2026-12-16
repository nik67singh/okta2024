/**
 * @jest-environment node
 */
import { GET } from './route';
import * as client from '@/lib/langgraphClient';

jest.mock('@/lib/langgraphClient', () => {
  const actual = jest.requireActual('@/lib/langgraphClient');
  return {
    ...actual,
    getThreadHistory: jest.fn(),
  };
});

const getHistoryMock = client.getThreadHistory as jest.Mock;

const ctx = { params: Promise.resolve({ id: 'abc' }) };

describe('GET /api/langgraph/threads/[id]/history', () => {
  beforeEach(() => jest.clearAllMocks());

  it('returns the message history from upstream', async () => {
    getHistoryMock.mockResolvedValue({
      messages: [{ id: 'm1', role: 'human', content: 'hi' }],
    });
    const req = new Request('http://test/api/langgraph/threads/abc/history', {
      headers: { cookie: 'okta1_session=test' },
    });
    const res = await GET(req as never, ctx);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.messages[0].content).toBe('hi');
    expect(getHistoryMock).toHaveBeenCalledWith('okta1_session=test', 'abc');
  });
});
