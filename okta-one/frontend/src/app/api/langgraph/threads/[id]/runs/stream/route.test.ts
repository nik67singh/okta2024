/**
 * @jest-environment node
 */
import { POST } from './route';
import * as client from '@/lib/langgraphClient';

jest.mock('@/lib/langgraphClient', () => {
  const actual = jest.requireActual('@/lib/langgraphClient');
  return {
    ...actual,
    openRunStream: jest.fn(),
  };
});

const openStreamMock = client.openRunStream as jest.Mock;

const ctx = { params: Promise.resolve({ id: 'abc' }) };

function makeReq(body: unknown): Request {
  return new Request('http://test/api/langgraph/threads/abc/runs/stream', {
    method: 'POST',
    headers: {
      cookie: 'okta1_session=test',
      'content-type': 'application/json',
    },
    body: JSON.stringify(body),
  });
}

function makeUpstream(
  status: number,
  body: string | object,
  contentType = 'text/event-stream'
): Response {
  if (typeof body === 'object') {
    return new Response(JSON.stringify(body), {
      status,
      headers: { 'content-type': 'application/json' },
    });
  }
  const encoder = new TextEncoder();
  const stream = new ReadableStream({
    start(c) {
      c.enqueue(encoder.encode(body));
      c.close();
    },
  });
  return new Response(stream, {
    status,
    headers: { 'content-type': contentType },
  });
}

function makeQuietUpstream(): Response {
  const stream = new ReadableStream<Uint8Array>({
    start() {
      // Keep the upstream open without emitting any data. The BFF route should
      // still emit periodic SSE comments to keep the browser-facing ALB alive.
    },
  });
  return new Response(stream, {
    status: 200,
    headers: { 'content-type': 'text/event-stream' },
  });
}

describe('POST /api/langgraph/threads/[id]/runs/stream', () => {
  beforeEach(() => {
    jest.useRealTimers();
    jest.clearAllMocks();
  });

  afterEach(() => jest.useRealTimers());

  it('proxies the SSE body straight through with the right headers', async () => {
    openStreamMock.mockResolvedValue(
      makeUpstream(200, 'event: custom\ndata: {"x":1}\n\n')
    );
    const res = await POST(makeReq({ message: 'hi' }) as never, ctx);
    expect(res.status).toBe(200);
    expect(res.headers.get('content-type')).toBe('text/event-stream');
    expect(res.headers.get('cache-control')).toContain('no-cache');
    const text = await res.text();
    expect(text).toContain('event: custom');
  });

  it('emits keepalive comments while the upstream stream is quiet', async () => {
    jest.useFakeTimers();
    openStreamMock.mockResolvedValue(makeQuietUpstream());

    const res = await POST(makeReq({ message: 'hi' }) as never, ctx);
    expect(res.status).toBe(200);
    expect(res.body).toBeTruthy();

    const reader = res.body!.getReader();
    const read = reader.read();

    jest.advanceTimersByTime(15_000);

    await expect(read).resolves.toEqual({
      done: false,
      value: new TextEncoder().encode(': keepalive\n\n'),
    });

    await reader.cancel();
  });

  it('forwards message + cookie + threadId to upstream', async () => {
    openStreamMock.mockResolvedValue(makeUpstream(200, ''));
    await POST(makeReq({ message: 'hello' }) as never, ctx);
    expect(openStreamMock).toHaveBeenCalledWith(
      'okta1_session=test',
      'abc',
      'hello',
      undefined
    );
  });

  it('forwards form_values alongside message to upstream', async () => {
    openStreamMock.mockResolvedValue(makeUpstream(200, ''));
    await POST(
      makeReq({ message: '', form_values: { q1: 'prod' } }) as never,
      ctx
    );
    expect(openStreamMock).toHaveBeenCalledWith(
      'okta1_session=test',
      'abc',
      '',
      { q1: 'prod' }
    );
  });

  it('returns 400 on missing message', async () => {
    const res = await POST(makeReq({}) as never, ctx);
    expect(res.status).toBe(400);
  });

  it('accepts an empty message when form_values is present', async () => {
    openStreamMock.mockResolvedValue(makeUpstream(200, ''));
    const res = await POST(
      makeReq({ message: '', form_values: { q1: 'prod' } }) as never,
      ctx
    );
    expect(res.status).toBe(200);
  });

  it('returns 400 on non-JSON body', async () => {
    const req = new Request(
      'http://test/api/langgraph/threads/abc/runs/stream',
      {
        method: 'POST',
        headers: { cookie: 'x' },
        body: 'not json',
      }
    );
    const res = await POST(req as never, ctx);
    expect(res.status).toBe(400);
  });

  it('propagates non-2xx upstream status + detail', async () => {
    openStreamMock.mockResolvedValue(
      makeUpstream(401, { detail: 'not_authenticated' })
    );
    const res = await POST(makeReq({ message: 'hi' }) as never, ctx);
    expect(res.status).toBe(401);
    expect(await res.json()).toEqual({ error: 'not_authenticated' });
  });

  it('returns 502 when the upstream fetch throws', async () => {
    openStreamMock.mockRejectedValue(new Error('ECONNREFUSED'));
    const res = await POST(makeReq({ message: 'hi' }) as never, ctx);
    expect(res.status).toBe(502);
  });
});
