/**
 * /api/langgraph/threads/[id]/runs/stream — SSE proxy.
 *
 * Pipes the FastAPI SSE response straight through to the browser without
 * buffering. The browser's EventSource / fetch-reader consumer gets the
 * stream verbatim: same events, same ordering, same timing.
 */
import { type NextRequest, NextResponse } from 'next/server';
import { openRunStream } from '@/lib/langgraphClient';

type Ctx = { params: Promise<{ id: string }> };

const HEARTBEAT_INTERVAL_MS = 15_000;
const SSE_HEARTBEAT = new TextEncoder().encode(': keepalive\n\n');

function withHeartbeat(
  source: ReadableStream<Uint8Array>
): ReadableStream<Uint8Array> {
  let reader: ReadableStreamDefaultReader<Uint8Array> | undefined;
  let pendingRead: Promise<ReadableStreamReadResult<Uint8Array>> | undefined;

  return new ReadableStream<Uint8Array>(
    {
      start() {
        reader = source.getReader();
      },
      async pull(controller) {
        if (!reader) return;
        pendingRead ??= reader.read();

        let heartbeatTimer: ReturnType<typeof setTimeout> | undefined;
        const heartbeat = new Promise<'heartbeat'>((resolve) => {
          heartbeatTimer = setTimeout(
            () => resolve('heartbeat'),
            HEARTBEAT_INTERVAL_MS
          );
        });

        try {
          const result = await Promise.race([
            pendingRead.then((read) => ({ type: 'read' as const, read })),
            heartbeat,
          ]);
          if (heartbeatTimer) clearTimeout(heartbeatTimer);

          if (result === 'heartbeat') {
            controller.enqueue(SSE_HEARTBEAT);
            return;
          }

          pendingRead = undefined;
          const { value, done } = result.read;
          if (done) {
            reader.releaseLock();
            reader = undefined;
            controller.close();
            return;
          }
          if (value) controller.enqueue(value);
        } catch (err) {
          if (heartbeatTimer) clearTimeout(heartbeatTimer);
          controller.error(err);
        }
      },
      async cancel(reason) {
        try {
          await reader?.cancel(reason);
        } finally {
          reader?.releaseLock();
          reader = undefined;
          pendingRead = undefined;
        }
      },
    },
    // Do not prefetch from upstream just to fill this wrapper's queue. Pull only
    // when the downstream response consumer asks for data.
    { highWaterMark: 0 }
  );
}

export async function POST(
  req: NextRequest,
  ctx: Ctx
): Promise<NextResponse | Response> {
  const { id } = await ctx.params;
  const cookie = req.headers.get('cookie') ?? '';

  let message = '';
  let formValues: Record<string, string> | undefined;
  try {
    const body = (await req.json()) as {
      message?: string;
      form_values?: Record<string, string>;
    };
    message = body.message ?? '';
    formValues = body.form_values;
  } catch {
    return NextResponse.json(
      {
        error:
          'Invalid JSON body — expected { message?: string } or { form_values?: Record<string, string> }',
      },
      { status: 400 }
    );
  }
  // The wire contract allows an empty `message` when `form_values` carries
  // the actual answer (e.g. `{"message": "", "form_values": {"q1": "prod"}}`)
  // — only reject when both are absent.
  if (!message && !formValues) {
    return NextResponse.json(
      { error: 'message or form_values is required' },
      { status: 400 }
    );
  }

  let upstream: Response;
  try {
    upstream = await openRunStream(cookie, id, message, formValues);
  } catch (err) {
    console.error('[langgraph/runs/stream] upstream fetch failed:', err);
    return NextResponse.json({ error: 'server_error' }, { status: 502 });
  }

  if (!upstream.ok) {
    let detail = upstream.statusText;
    try {
      const body = (await upstream.json()) as { detail?: string };
      detail = body.detail ?? detail;
    } catch {
      // ignore
    }
    return NextResponse.json({ error: detail }, { status: upstream.status });
  }

  if (!upstream.body) {
    return NextResponse.json({ error: 'empty upstream body' }, { status: 502 });
  }

  // Pipe the SSE body through, adding BFF-local keepalives for the browser-facing
  // ALB. The API also emits heartbeats, but this protects the final hop even if
  // the upstream is quiet or small chunks are buffered before reaching Next.js.
  return new Response(withHeartbeat(upstream.body), {
    status: 200,
    headers: {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache, no-transform',
      Connection: 'keep-alive',
      'X-Accel-Buffering': 'no',
    },
  });
}
