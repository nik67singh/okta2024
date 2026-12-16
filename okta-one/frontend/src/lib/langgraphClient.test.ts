/**
 * @jest-environment node
 *
 * After consolidating onto `serverFetch`, `lgFetch` must still throw the
 * distinct `LangGraphApiError` (the BFF routes branch on
 * `instanceof LangGraphApiError`). These tests guard that wiring + a happy path.
 */
import { getThread, LangGraphApiError, openRunStream } from './langgraphClient';

const fetchMock = jest.fn();

beforeEach(() => {
  fetchMock.mockReset();
  global.fetch = fetchMock as unknown as typeof fetch;
});

describe('langgraphClient', () => {
  it('resolves the parsed thread on success', async () => {
    const thread = { thread_id: 't1', title: 'Hi', title_status: 'ready' };
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify(thread), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      })
    );
    await expect(getThread('okta1_session=s', 't1')).resolves.toMatchObject({
      thread_id: 't1',
      title_status: 'ready',
    });
  });

  it('throws LangGraphApiError (not a plain ApiError) with status + detail', async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ detail: 'not found' }), {
        status: 404,
        headers: { 'content-type': 'application/json' },
      })
    );
    try {
      await getThread('okta1_session=s', 'missing');
      throw new Error('expected getThread to reject');
    } catch (err) {
      expect(err).toBeInstanceOf(LangGraphApiError);
      expect((err as LangGraphApiError).status).toBe(404);
      expect((err as LangGraphApiError).detail).toBe('not found');
    }
  });

  it('sends only message when formValues is omitted', async () => {
    fetchMock.mockResolvedValue(new Response('', { status: 200 }));
    await openRunStream('okta1_session=s', 't1', 'hi');
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toContain('/api/v2/langgraph/threads/t1/runs/stream');
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({
      message: 'hi',
    });
  });

  it('includes form_values in the body when provided', async () => {
    fetchMock.mockResolvedValue(new Response('', { status: 200 }));
    await openRunStream('okta1_session=s', 't1', '', { q1: 'prod' });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toContain('/api/v2/langgraph/threads/t1/runs/stream');
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({
      message: '',
      form_values: { q1: 'prod' },
    });
  });
});
