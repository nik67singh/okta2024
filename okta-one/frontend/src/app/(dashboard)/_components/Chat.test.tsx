/**
 * Guards the Chat streaming wiring after the agentStream refactor:
 *  - on mount it loads the thread once,
 *  - sending a message drives the shared `runAgent` SSE generator and then
 *    re-fetches the canonical thread via `getThread`,
 *  - a stream failure surfaces an error and does NOT refetch.
 */
import {
  act,
  render,
  screen,
  fireEvent,
  waitFor,
} from '@testing-library/react';
import { FC, useEffect, useState } from 'react';
import { Chat } from './Chat';
import { ThreadProvider, useThread } from '../_context/ThreadContext';
import { runAgent } from '@/lib/agentStream';
import { getThread } from '@/app/actions';

jest.mock('@/lib/agentStream', () => ({
  AgentStreamError: class AgentStreamError extends Error {},
  runAgent: jest.fn(),
}));
jest.mock('@/app/actions', () => ({ getThread: jest.fn() }));

const runAgentMock = runAgent as jest.Mock;
const getThreadMock = getThread as jest.Mock;

const PLACEHOLDER = 'Ask anything across IT, People, Travel, Expense…';

function renderChat() {
  return render(
    <ThreadProvider>
      <Chat threadId="t1" />
    </ThreadProvider>
  );
}

async function send(text: string) {
  const textarea = (await screen.findByPlaceholderText(
    PLACEHOLDER
  )) as HTMLTextAreaElement;
  const form = textarea.closest('form') as HTMLFormElement;
  await act(async () => {
    fireEvent.change(textarea, { target: { value: text } });
    fireEvent.submit(form);
  });
}

beforeEach(() => {
  runAgentMock.mockReset();
  getThreadMock.mockReset();
  getThreadMock.mockResolvedValue({ title: 'Thread', messages: [] });
});

describe('Chat — streaming wiring', () => {
  it('loads the thread once on mount', async () => {
    renderChat();
    await waitFor(() => expect(getThreadMock).toHaveBeenCalledTimes(1));
    expect(getThreadMock).toHaveBeenCalledWith('t1');
  });

  it('shows a lightweight status while an existing thread history loads', async () => {
    getThreadMock.mockReturnValue(new Promise(() => {}));

    renderChat();

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Loading conversation...'
    );
    expect(screen.getByPlaceholderText(PLACEHOLDER)).toBeDisabled();
  });

  it('shows an Odyssey error banner and disables input when the thread fails to load', async () => {
    getThreadMock.mockRejectedValue(new Error('history failed'));

    renderChat();

    expect(
      await screen.findByText("Couldn't load this conversation.")
    ).toBeInTheDocument();
    expect(screen.getByPlaceholderText(PLACEHOLDER)).toBeDisabled();
  });

  it('runs the agent stream then refetches the thread on send', async () => {
    runAgentMock.mockImplementation(async function* () {
      yield 'Thinking…';
    });
    renderChat();
    await waitFor(() => expect(getThreadMock).toHaveBeenCalledTimes(1));

    await send('what is my pto balance');

    await waitFor(() => expect(runAgentMock).toHaveBeenCalledTimes(1));
    expect(runAgentMock.mock.calls[0][0]).toBe('t1');
    expect(runAgentMock.mock.calls[0][1]).toBe('what is my pto balance');
    // After the stream closes, the canonical thread is refetched.
    await waitFor(() => expect(getThreadMock).toHaveBeenCalledTimes(2));
  });

  it('does not refetch the thread when the stream fails', async () => {
    runAgentMock.mockImplementation(async function* () {
      throw new Error('stream failed: 500 Internal Server Error');
    });
    renderChat();
    await waitFor(() => expect(getThreadMock).toHaveBeenCalledTimes(1));

    await send('trigger a failure');

    // The failure surfaces an error message in the conversation…
    await screen.findByText('Something went wrong. Please try again.');
    expect(runAgentMock).toHaveBeenCalledTimes(1);
    // …and the error path returns before the getThread refetch.
    expect(getThreadMock).toHaveBeenCalledTimes(1);
  });

  it('uses backend history after HITL submit instead of appending raw decision text', async () => {
    let finishStream!: () => void;
    runAgentMock.mockImplementation(async function* () {
      yield 'Submitting request';
      await new Promise<void>((resolve) => {
        finishStream = resolve;
      });
    });
    getThreadMock
      .mockResolvedValueOnce({
        title: 'Thread',
        messages: [
          {
            id: 'hitl-1',
            role: 'ai',
            content: 'Please submit.',
            timestamp: '2024-01-01T00:00:00Z',
            hitl: {
              type: 'tool_approval',
              title: 'Badge access request',
              summary: 'Submit badge request.',
              decisions: ['submit', 'cancel'],
            },
          },
        ],
      })
      .mockResolvedValueOnce({
        title: 'Thread',
        messages: [
          {
            id: 'hitl-1',
            role: 'ai',
            content: 'Please submit.',
            timestamp: '2024-01-01T00:00:00Z',
            hitl: {
              type: 'tool_approval',
              title: 'Badge access request',
              summary: 'Submit badge request.',
              decisions: ['submit', 'cancel'],
            },
          },
          {
            id: 'decision-1',
            role: 'human',
            content: 'Submitted',
            timestamp: '2024-01-01T00:00:01Z',
          },
          {
            id: 'ai-1',
            role: 'ai',
            content: 'Ticket created.',
            timestamp: '2024-01-01T00:00:02Z',
          },
        ],
      });

    renderChat();

    fireEvent.click(await screen.findByRole('button', { name: /submit/i }));

    await waitFor(() => expect(runAgentMock).toHaveBeenCalledTimes(1));
    expect(runAgentMock.mock.calls[0][1]).toBe('submit');
    await screen.findByText(/^submit$/i);

    await act(async () => {
      finishStream();
    });

    await screen.findByText('Ticket created.');
    expect(screen.getByText('Submitted')).toBeInTheDocument();
    expect(screen.queryByText(/^submit$/)).not.toBeInTheDocument();
  });

  it('sends HITL cancel action when cancelling via review form', async () => {
    let finishStream!: () => void;
    runAgentMock.mockImplementation(async function* () {
      yield 'Cancelling request';
      await new Promise<void>((resolve) => {
        finishStream = resolve;
      });
    });

    getThreadMock
      .mockResolvedValueOnce({
        title: 'Thread',
        messages: [
          {
            id: 'hitl-1',
            role: 'ai',
            content: 'Please review.',
            timestamp: '2024-01-01T00:00:00Z',
            hitl: {
              type: 'tool_approval',
              title: 'Badge access request',
              summary: 'Submit badge request.',
              decisions: ['submit', 'cancel'],
            },
          },
        ],
      })
      .mockResolvedValueOnce({
        title: 'Thread',
        messages: [
          {
            id: 'hitl-1',
            role: 'ai',
            content: 'Please review.',
            timestamp: '2024-01-01T00:00:00Z',
            hitl: {
              type: 'tool_approval',
              title: 'Badge access request',
              summary: 'Submit badge request.',
              decisions: ['submit', 'cancel'],
            },
          },
          {
            id: 'decision-1',
            role: 'human',
            content: 'Cancel',
            timestamp: '2024-01-01T00:00:01Z',
          },
          {
            id: 'ai-1',
            role: 'ai',
            content: 'Request cancelled.',
            timestamp: '2024-01-01T00:00:02Z',
          },
        ],
      });

    renderChat();

    fireEvent.click(await screen.findByRole('button', { name: /cancel/i }));

    await waitFor(() => expect(runAgentMock).toHaveBeenCalledTimes(1));
    expect(runAgentMock.mock.calls[0][1]).toBe('cancel');
    await screen.findByText(/^cancel$/i);

    await act(async () => {
      finishStream();
    });

    await screen.findByText('Request cancelled.');
  });

  it('shows a temporary HITL form summary but sends only form_values to the stream', async () => {
    let finishStream!: () => void;
    runAgentMock.mockImplementation(async function* () {
      yield 'Submitting details';
      await new Promise<void>((resolve) => {
        finishStream = resolve;
      });
    });
    getThreadMock
      .mockResolvedValueOnce({
        title: 'Thread',
        messages: [
          {
            id: 'hitl-form-1',
            role: 'ai',
            content: 'Please provide deployment details.',
            timestamp: '2024-01-01T00:00:00Z',
            hitl: {
              type: 'ask_user',
              title: '',
              summary: '',
              decisions: [],
              form: {
                title: 'A few more details',
                description: 'Please answer so I can continue.',
                fields: [
                  {
                    id: 'environment',
                    component_type: 'input_text',
                    label: 'Which environment?',
                    value: 'prod',
                    required: true,
                  },
                ],
                actions: [
                  {
                    id: 'submit',
                    label: 'Continue',
                    action: 'submit',
                    variant: 'secondary',
                  },
                ],
              },
            },
          },
        ],
      })
      .mockResolvedValueOnce({
        title: 'Thread',
        messages: [
          {
            id: 'backend-human-1',
            role: 'human',
            content: 'Backend custom form summary',
            timestamp: '2024-01-01T00:00:01Z',
          },
          {
            id: 'backend-ai-1',
            role: 'ai',
            content: 'Request completed.',
            timestamp: '2024-01-01T00:00:02Z',
          },
        ],
      });

    renderChat();

    fireEvent.click(await screen.findByRole('button', { name: 'Continue' }));

    await screen.findByText((content) => content.includes('Submitted summary'));
    await waitFor(() => expect(runAgentMock).toHaveBeenCalledTimes(1));
    expect(runAgentMock.mock.calls[0][1]).toBe('submit');
    expect(runAgentMock.mock.calls[0][3]).toEqual({ environment: 'prod' });

    await act(async () => {
      finishStream();
    });

    await screen.findByText('Backend custom form summary');
    expect(
      screen.queryByText((content) => content.includes('Submitted summary'))
    ).not.toBeInTheDocument();
  });

  // Harness that seeds a pending message before Chat first renders, then
  // keeps ThreadProvider mounted across unmount/remount of Chat to simulate
  // "navigate away mid-stream, then come back".
  const makeHarness = (threadId: string): FC<{ show: boolean }> => {
    function Harness({ show }: { show: boolean }) {
      const { addMessage } = useThread();
      const [seeded, setSeeded] = useState(false);
      useEffect(() => {
        if (!seeded) {
          addMessage(threadId, {
            id: threadId,
            role: 'human',
            content: 'hello',
            timestamp: '2024-01-01T00:00:00Z',
          });
          setSeeded(true);
        }
      }, [addMessage, seeded]);
      if (!seeded) return null;
      return show ? <Chat threadId={threadId} /> : null;
    }
    return Harness;
  };

  it('shows the pending first prompt while the new thread is still loading', async () => {
    getThreadMock.mockReturnValue(new Promise(() => {}));

    const Harness = makeHarness('t1');
    render(
      <ThreadProvider>
        <Harness show />
      </ThreadProvider>
    );

    expect(await screen.findByText('hello')).toBeInTheDocument();
    expect(screen.getByText('Thinking...')).toBeInTheDocument();
    expect(runAgentMock).not.toHaveBeenCalled();
  });

  it('re-streams the pending message on remount when the backend has not yet processed it', async () => {
    // Block runAgent until the abort signal fires so we can unmount mid-stream.
    runAgentMock.mockImplementation(async function* (
      _threadId: string,
      _msg: string,
      signal: AbortSignal
    ) {
      yield 'Thinking…';
      await new Promise<never>((_, reject) => {
        const fire = () =>
          reject(Object.assign(new Error('aborted'), { name: 'AbortError' }));
        if (signal.aborted) fire();
        else signal.addEventListener('abort', fire);
      });
    });
    // Backend returns empty — message was never stored.
    getThreadMock.mockResolvedValue({ title: 'Thread', messages: [] });

    const Harness = makeHarness('t1');
    const ui = (show: boolean) => (
      <ThreadProvider>
        <Harness show={show} />
      </ThreadProvider>
    );

    const { rerender } = render(ui(true));
    // First mount: init() checks backend (empty) → streams.
    await waitFor(() => expect(runAgentMock).toHaveBeenCalledTimes(1));

    // Navigate away mid-stream — unmount but keep provider (pending message
    // is NOT cleared on abort with the new behaviour).
    rerender(ui(false));
    await act(async () => {});

    // Navigate back — backend is still empty so init() streams again.
    rerender(ui(true));
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 50));
    });

    // Pending message was preserved on abort, so the remount re-streams it.
    expect(runAgentMock).toHaveBeenCalledTimes(2);
  });

  it('does not re-stream on remount when the backend already has the message', async () => {
    // Block runAgent until abort so we can unmount mid-stream.
    runAgentMock.mockImplementation(async function* (
      _threadId: string,
      _msg: string,
      signal: AbortSignal
    ) {
      yield 'Thinking…';
      await new Promise<never>((_, reject) => {
        const fire = () =>
          reject(Object.assign(new Error('aborted'), { name: 'AbortError' }));
        if (signal.aborted) fire();
        else signal.addEventListener('abort', fire);
      });
    });
    // First call returns empty (before the stream runs); subsequent calls
    // return the message (simulating the backend having processed it).
    getThreadMock
      .mockResolvedValueOnce({ title: 'Thread', messages: [] })
      .mockResolvedValue({
        title: 'Thread',
        messages: [
          {
            id: 't1',
            role: 'human',
            content: 'hello',
            timestamp: '2024-01-01T00:00:00Z',
          },
        ],
      });

    const Harness = makeHarness('t1');
    const ui = (show: boolean) => (
      <ThreadProvider>
        <Harness show={show} />
      </ThreadProvider>
    );

    const { rerender } = render(ui(true));
    await waitFor(() => expect(runAgentMock).toHaveBeenCalledTimes(1));

    rerender(ui(false));
    await act(async () => {});

    // Remount — backend now has the message, so init() shows it without
    // calling runAgent again.
    rerender(ui(true));
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 50));
    });

    expect(runAgentMock).toHaveBeenCalledTimes(1);
  });
});
