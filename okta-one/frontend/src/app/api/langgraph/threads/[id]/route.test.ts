/**
 * @jest-environment node
 */
import { DELETE, GET } from './route';
import * as client from '@/lib/langgraphClient';
import { LangGraphApiError } from '@/lib/langgraphClient';

jest.mock('@/lib/langgraphClient', () => {
  const actual = jest.requireActual('@/lib/langgraphClient');
  return {
    ...actual,
    getThread: jest.fn(),
    deleteThread: jest.fn(),
  };
});

const getThreadMock = client.getThread as jest.Mock;
const deleteThreadMock = client.deleteThread as jest.Mock;

function makeReq(method: 'GET' | 'DELETE'): Request {
  return new Request('http://test/api/langgraph/threads/abc', {
    method,
    headers: { cookie: 'okta1_session=test' },
  });
}

const ctx = { params: Promise.resolve({ id: 'abc' }) };

describe('GET /api/langgraph/threads/[id]', () => {
  beforeEach(() => jest.clearAllMocks());

  it('returns the thread from upstream', async () => {
    getThreadMock.mockResolvedValue({ thread_id: 'abc', title: 'hi' });
    const res = await GET(makeReq('GET') as never, ctx);
    expect(res.status).toBe(200);
    expect(await res.json()).toMatchObject({ thread_id: 'abc' });
  });

  it('passes the route id to the upstream client', async () => {
    getThreadMock.mockResolvedValue({ thread_id: 'abc' });
    await GET(makeReq('GET') as never, ctx);
    expect(getThreadMock).toHaveBeenCalledWith('okta1_session=test', 'abc');
  });

  it('propagates 404 from upstream', async () => {
    getThreadMock.mockRejectedValue(new LangGraphApiError(404, 'not found'));
    const res = await GET(makeReq('GET') as never, ctx);
    expect(res.status).toBe(404);
  });
});

describe('DELETE /api/langgraph/threads/[id]', () => {
  beforeEach(() => jest.clearAllMocks());

  it('returns {ok: true} from upstream', async () => {
    deleteThreadMock.mockResolvedValue({ ok: true });
    const res = await DELETE(makeReq('DELETE') as never, ctx);
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: true });
    expect(deleteThreadMock).toHaveBeenCalledWith('okta1_session=test', 'abc');
  });
});
