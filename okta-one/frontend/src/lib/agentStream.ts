/**
 * SSE consumer for the LangGraph Platform agent stream (browser-side).
 *
 * LGP emits on two channels:
 *   - `event: values` — cumulative graph state at each node checkpoint. The
 *     `data` payload wraps the UI messages under a `.ui[]` array.
 *   - `event: custom` — realtime `push_ui_message` events emitted mid-node,
 *     so adaptive-thinking sentences arrive as the model produces them
 *     instead of being batched into the reasoner's checkpoint frame. The
 *     `data` payload IS the UIMessage itself (no `.ui[]` wrapper).
 *
 * Both channels feed the same `lastLabel` dedupe so a step surfaced via
 * `custom` is not re-yielded when the trailing `values` snapshot carries it.
 *
 * The final answer is intentionally not surfaced here: a postprocess node
 * personalizes it after the stream's `final_answer` is emitted, so callers read
 * the canonical answer from `getThread` once the stream closes.
 *
 * Aborts surface as the underlying fetch/`reader` `AbortError`, so callers can
 * distinguish cancellation from real failures.
 */

interface ThinkingFrame {
  name?: string;
  props?: { steps?: { text?: string }[] };
}

const GENERIC_STREAM_ERROR = 'Something went wrong. Please try again.';

export class AgentStreamError extends Error {
  constructor(
    message: string,
    public readonly code?: string
  ) {
    super(message);
    this.name = 'AgentStreamError';
  }
}

function parseStreamError(data: string): AgentStreamError {
  try {
    const payload = JSON.parse(data) as { error?: string; message?: string };
    return new AgentStreamError(
      payload.message ||
        payload.error ||
        'The assistant hit an internal error.',
      payload.error
    );
  } catch {
    return new AgentStreamError('The assistant hit an internal error.');
  }
}

export async function* runAgent(
  threadId: string,
  message: string,
  signal: AbortSignal,
  formValues?: Record<string, string>
): AsyncGenerator<string> {
  const res = await fetch(
    `/api/langgraph/threads/${encodeURIComponent(threadId)}/runs/stream`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      // Keep `message` populated for the visible conversation transcript;
      // structured answers travel in `form_values`.
      body: JSON.stringify(
        formValues ? { message, form_values: formValues } : { message }
      ),
      signal,
    }
  );

  if (!res.ok) {
    let message = `stream failed: ${res.status} ${res.statusText}`;
    try {
      const payload = (await res.json()) as {
        error?: string;
        detail?: string;
        message?: string;
      };
      message = payload.message || payload.detail || payload.error || message;
      if (message === 'server_error') message = GENERIC_STREAM_ERROR;
    } catch {
      // Keep the status-based fallback for non-JSON upstream failures.
    }
    throw new AgentStreamError(message, String(res.status));
  }

  if (!res.body) {
    throw new Error(`stream failed: ${res.status} ${res.statusText}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let currentEvent = '';
  let lastLabel = '';

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() ?? '';

      for (const rawLine of lines) {
        const line = rawLine.replace(/\r$/, '');
        if (line === '') {
          // Per SSE spec, a blank line dispatches and resets event fields.
          currentEvent = '';
          continue;
        }

        if (line.startsWith('event:')) {
          currentEvent = line.slice(6).trim();
          continue;
        }

        if (!line.startsWith('data:')) continue;

        const data = line.slice(5).trim();

        // 1. Check for error events early
        if (currentEvent === 'error') {
          throw parseStreamError(data);
        }

        let frames: ThinkingFrame[];

        try {
          const payload = JSON.parse(data);

          // 2. Parse and map frames depending on stream event type
          if (currentEvent === 'values') {
            frames = (payload as { ui?: ThinkingFrame[] }).ui ?? [];
          } else if (
            currentEvent === 'custom' ||
            currentEvent.startsWith('custom|')
          ) {
            // Custom-channel payload IS the UIMessage; wrap for shared handling.
            frames = [payload as ThinkingFrame];
          } else {
            continue;
          }
        } catch {
          continue;
        }

        for (const frame of frames) {
          if (frame.name !== 'thinking') continue;
          const steps = frame.props?.steps ?? [];
          const text = steps[steps.length - 1]?.text;
          if (text && text !== lastLabel) {
            lastLabel = text;
            yield text;
          }
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}
