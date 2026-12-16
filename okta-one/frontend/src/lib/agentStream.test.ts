/**
 * Guards the browser-side SSE consumer. The agent stream only surfaces the
 * latest `ui.thinking` step label, de-duped, and intentionally never yields the
 * (non-personalized) streamed answer. These tests lock in the SSE parsing,
 * de-duplication, malformed-frame tolerance, and error/abort behavior.
 */
import { AgentStreamError, runAgent } from './agentStream';

const fetchMock = jest.fn();

/** Build a fake streaming Response whose body replays `sse`. */
function streamRes(sse: string, ok = true, status = 200): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode(sse));
      controller.close();
    },
  });
  return { ok, status, statusText: 'OK', body } as unknown as Response;
}

function thinkingFrame(...steps: string[]): string {
  const payload = {
    ui: [
      { name: 'thinking', props: { steps: steps.map((text) => ({ text })) } },
    ],
  };
  return `event: values\ndata: ${JSON.stringify(payload)}\n\n`;
}

async function collect(
  signal = new AbortController().signal
): Promise<string[]> {
  const out: string[] = [];
  for await (const label of runAgent('abc', 'hi', signal)) out.push(label);
  return out;
}

beforeEach(() => {
  fetchMock.mockReset();
  global.fetch = fetchMock as unknown as typeof fetch;
});

describe('runAgent', () => {
  it('yields the latest thinking-step label from each values frame', async () => {
    fetchMock.mockResolvedValue(
      streamRes(
        thinkingFrame('Looking it up') +
          thinkingFrame('Looking it up', 'Drafting')
      )
    );
    await expect(collect()).resolves.toEqual(['Looking it up', 'Drafting']);
  });

  it('de-dupes identical consecutive labels (no redundant yields)', async () => {
    fetchMock.mockResolvedValue(
      streamRes(
        thinkingFrame('Same') + thinkingFrame('Same') + thinkingFrame('Same')
      )
    );
    await expect(collect()).resolves.toEqual(['Same']);
  });

  it('ignores events other than `values`', async () => {
    fetchMock.mockResolvedValue(
      streamRes(
        'event: metadata\ndata: {"run_id":"1"}\n\n' + thinkingFrame('Go')
      )
    );
    await expect(collect()).resolves.toEqual(['Go']);
  });

  it('never surfaces the streamed final_answer', async () => {
    const withAnswer =
      'event: values\ndata: {"final_answer":"DO NOT SHOW","ui":[]}\n\n';
    fetchMock.mockResolvedValue(
      streamRes(withAnswer + thinkingFrame('Working'))
    );
    await expect(collect()).resolves.toEqual(['Working']);
  });

  it('tolerates malformed JSON data lines', async () => {
    fetchMock.mockResolvedValue(
      streamRes(
        'event: values\ndata: {not json}\n\n' + thinkingFrame('Recovered')
      )
    );
    await expect(collect()).resolves.toEqual(['Recovered']);
  });

  it('handles CRLF line endings', async () => {
    const crlf = thinkingFrame('Win').replace(/\n/g, '\r\n');
    fetchMock.mockResolvedValue(streamRes(crlf));
    await expect(collect()).resolves.toEqual(['Win']);
  });

  it('throws when the response is not ok', async () => {
    fetchMock.mockResolvedValue(streamRes('', false, 500));
    await expect(collect()).rejects.toThrow('stream failed: 500');
  });

  it('surfaces a JSON error returned before the SSE stream starts', async () => {
    fetchMock.mockResolvedValue({
      ok: false,
      status: 401,
      statusText: 'Unauthorized',
      body: null,
      json: jest.fn().mockResolvedValue({
        error: 'Dex authorization is missing; sign in again',
      }),
    } as unknown as Response);

    await expect(collect()).rejects.toMatchObject({
      name: 'AgentStreamError',
      message: 'Dex authorization is missing; sign in again',
      code: '401',
    } satisfies Partial<AgentStreamError>);
  });

  it('maps an opaque BFF server error to the generic user message', async () => {
    fetchMock.mockResolvedValue({
      ok: false,
      status: 502,
      statusText: 'Bad Gateway',
      body: null,
      json: jest.fn().mockResolvedValue({ error: 'server_error' }),
    } as unknown as Response);

    await expect(collect()).rejects.toMatchObject({
      name: 'AgentStreamError',
      message: 'Something went wrong. Please try again.',
      code: '502',
    } satisfies Partial<AgentStreamError>);
  });

  it('throws when the response has no body', async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      status: 200,
      statusText: 'OK',
      body: null,
    } as unknown as Response);
    await expect(collect()).rejects.toThrow('stream failed');
  });

  it('throws when the SSE stream emits an error event', async () => {
    fetchMock.mockResolvedValue(
      streamRes(
        'event: metadata\ndata: {"run_id":"1"}\n\n' +
          'event: values\ndata: {"ui":[]}\n\n' +
          'event: error\ndata: {"error":"UndefinedColumn","message":"An internal error occurred"}\n\n'
      )
    );

    await expect(collect()).rejects.toMatchObject({
      name: 'AgentStreamError',
      message: 'An internal error occurred',
      code: 'UndefinedColumn',
    } satisfies Partial<AgentStreamError>);
  });

  it('POSTs the message to the BFF stream route with the signal', async () => {
    fetchMock.mockResolvedValue(streamRes(thinkingFrame('x')));
    const signal = new AbortController().signal;
    await collect(signal);
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/langgraph/threads/abc/runs/stream',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ message: 'hi' }),
        signal,
      })
    );
  });

  it('propagates AbortError without swallowing it', async () => {
    const abort = Object.assign(new Error('aborted'), { name: 'AbortError' });
    fetchMock.mockRejectedValue(abort);
    await expect(collect()).rejects.toMatchObject({ name: 'AbortError' });
  });

  it('includes form_values in the POST body when provided', async () => {
    fetchMock.mockResolvedValue(streamRes(thinkingFrame('x')));
    const signal = new AbortController().signal;
    const out: string[] = [];
    for await (const label of runAgent('abc', 'hi', signal, { q1: 'prod' })) {
      out.push(label);
    }
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/langgraph/threads/abc/runs/stream',
      expect.objectContaining({
        body: JSON.stringify({ message: 'hi', form_values: { q1: 'prod' } }),
      })
    );
  });

  it('omits form_values from the POST body when not provided', async () => {
    fetchMock.mockResolvedValue(streamRes(thinkingFrame('x')));
    await collect();
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/langgraph/threads/abc/runs/stream',
      expect.objectContaining({
        body: JSON.stringify({ message: 'hi' }),
      })
    );
  });
});
