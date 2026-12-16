/**
 * /api/langgraph/threads/[id]/history — fetch message history for a thread.
 */
import { type NextRequest, NextResponse } from 'next/server';
import { getThreadHistory, LangGraphApiError } from '@/lib/langgraphClient';

type Ctx = { params: Promise<{ id: string }> };

export async function GET(req: NextRequest, ctx: Ctx): Promise<NextResponse> {
  const { id } = await ctx.params;
  const cookie = req.headers.get('cookie') ?? '';
  try {
    const data = await getThreadHistory(cookie, id);
    return NextResponse.json(data);
  } catch (err) {
    if (err instanceof LangGraphApiError) {
      return NextResponse.json({ error: err.detail }, { status: err.status });
    }
    console.error('[langgraph/threads/:id/history GET] unexpected error:', err);
    return NextResponse.json({ error: 'server_error' }, { status: 502 });
  }
}
