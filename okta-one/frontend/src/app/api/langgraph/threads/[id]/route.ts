/**
 * /api/langgraph/threads/[id] — get a single thread or delete it.
 */
import { type NextRequest, NextResponse } from 'next/server';
import {
  deleteThread,
  getThread,
  LangGraphApiError,
} from '@/lib/langgraphClient';

type Ctx = { params: Promise<{ id: string }> };

export async function GET(req: NextRequest, ctx: Ctx): Promise<NextResponse> {
  const { id } = await ctx.params;
  const cookie = req.headers.get('cookie') ?? '';
  try {
    const data = await getThread(cookie, id);
    return NextResponse.json(data);
  } catch (err) {
    return apiErrorToResponse(err, '[langgraph/threads/:id GET]');
  }
}

export async function DELETE(
  req: NextRequest,
  ctx: Ctx
): Promise<NextResponse> {
  const { id } = await ctx.params;
  const cookie = req.headers.get('cookie') ?? '';
  try {
    const data = await deleteThread(cookie, id);
    return NextResponse.json(data);
  } catch (err) {
    return apiErrorToResponse(err, '[langgraph/threads/:id DELETE]');
  }
}

function apiErrorToResponse(err: unknown, logTag: string): NextResponse {
  if (err instanceof LangGraphApiError) {
    return NextResponse.json({ error: err.detail }, { status: err.status });
  }
  console.error(logTag, 'unexpected error:', err);
  return NextResponse.json({ error: 'server_error' }, { status: 502 });
}
