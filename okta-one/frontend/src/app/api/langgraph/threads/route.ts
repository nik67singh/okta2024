/**
 * /api/langgraph/threads — list + create threads.
 *
 * Proxies to FastAPI /api/v1/langgraph/threads with the session cookie.
 * Ownership (per-user filtering) is enforced on the FastAPI side.
 */
import { type NextRequest, NextResponse } from 'next/server';
import {
  createThread,
  LangGraphApiError,
  listThreads,
} from '@/lib/langgraphClient';

export async function GET(req: NextRequest): Promise<NextResponse> {
  const cookie = req.headers.get('cookie') ?? '';
  try {
    const data = await listThreads(cookie);
    return NextResponse.json(data);
  } catch (err) {
    return apiErrorToResponse(err, '[langgraph/threads GET]');
  }
}

export async function POST(req: NextRequest): Promise<NextResponse> {
  const cookie = req.headers.get('cookie') ?? '';
  let body: { title?: string } = {};
  try {
    body = (await req.json()) as { title?: string };
  } catch {
    // empty body is fine — title is optional
  }
  try {
    const data = await createThread(cookie, body.title);
    return NextResponse.json(data, { status: 201 });
  } catch (err) {
    return apiErrorToResponse(err, '[langgraph/threads POST]');
  }
}

function apiErrorToResponse(err: unknown, logTag: string): NextResponse {
  if (err instanceof LangGraphApiError) {
    return NextResponse.json({ error: err.detail }, { status: err.status });
  }
  console.error(logTag, 'unexpected error:', err);
  return NextResponse.json({ error: 'server_error' }, { status: 502 });
}
