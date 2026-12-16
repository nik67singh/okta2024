/**
 * @jest-environment node
 */
import { GET, POST } from './route';
import * as client from '@/lib/langgraphClient';
import { LangGraphApiError } from '@/lib/langgraphClient';

jest.mock('@/lib/langgraphClient', () => {
  const actual = jest.requireActual('@/lib/langgraphClient');
  return {
    ...actual,
    listThreads: jest.fn(),
    createThread: jest.fn(),
  };
});

const listThreadsMock = client.listThreads as jest.Mock;
const createThreadMock = client.createThread as jest.Mock;

function makeReq(method: 'GET' | 'POST', body?: unknown): Request {
  const init: RequestInit = {
    method,
    headers: { cookie: 'okta1_session=test' },
  };
  if (body !== undefined) init.body = JSON.stringify(body);
  return new Request('http://test/api/langgraph/threads', init);
}

describe('GET /api/langgraph/threads', () => {
  beforeEach(() => jest.clearAllMocks());

  it('returns the list from the upstream client', async () => {
    listThreadsMock.mockResolvedValue({ threads: [{ thread_id: 't1' }] });
    const res = await GET(makeReq('GET') as never);
    expect(res.status).toBe(200);
    const body = await res.json();
    expect(body.threads[0].thread_id).toBe('t1');
  });

  it('forwards the session cookie to the upstream client', async () => {
    listThreadsMock.mockResolvedValue({ threads: [] });
    await GET(makeReq('GET') as never);
    expect(listThreadsMock).toHaveBeenCalledWith('okta1_session=test');
  });

  it('propagates LangGraphApiError status + detail', async () => {
    listThreadsMock.mockRejectedValue(
      new LangGraphApiError(401, 'not_authenticated')
    );
    const res = await GET(makeReq('GET') as never);
    expect(res.status).toBe(401);
    expect(await res.json()).toEqual({ error: 'not_authenticated' });
  });

  it('converts unknown errors to 502', async () => {
    listThreadsMock.mockRejectedValue(new Error('boom'));
    const res = await GET(makeReq('GET') as never);
    expect(res.status).toBe(502);
  });
});

describe('POST /api/langgraph/threads', () => {
  beforeEach(() => jest.clearAllMocks());

  it('creates a thread and returns it with status 201', async () => {
    createThreadMock.mockResolvedValue({
      thread_id: 'new-id',
      title: 'Hello',
    });
    const res = await POST(makeReq('POST', { title: 'Hello' }) as never);
    expect(res.status).toBe(201);
    expect(await res.json()).toMatchObject({ thread_id: 'new-id' });
    expect(createThreadMock).toHaveBeenCalledWith(
      'okta1_session=test',
      'Hello'
    );
  });

  it('tolerates an empty body', async () => {
    createThreadMock.mockResolvedValue({
      thread_id: 'x',
      title: 'New conversation',
    });
    const req = new Request('http://test/api/langgraph/threads', {
      method: 'POST',
      headers: { cookie: 'okta1_session=test' },
    });
    const res = await POST(req as never);
    expect(res.status).toBe(201);
    expect(createThreadMock).toHaveBeenCalledWith(
      'okta1_session=test',
      undefined
    );
  });
});
