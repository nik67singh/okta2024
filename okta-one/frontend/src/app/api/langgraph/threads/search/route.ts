/**
 * /api/langgraph/threads/search — full-text search over the caller's threads.
 *
 * Proxies to FastAPI /api/v1/langgraph/threads/search with the session cookie.
 * Per-user scoping is enforced on the FastAPI side.
 */
import { type NextRequest, NextResponse } from 'next/server';
import { LangGraphApiError, searchThreadsApi } from '@/lib/langgraphClient';

export async function GET(req: NextRequest): Promise<NextResponse> {
  const cookie = req.headers.get('cookie') ?? '';
  const { searchParams } = req.nextUrl;
  const q = searchParams.get('q') ?? '';
  const rawLimit = parseInt(searchParams.get('limit') ?? '', 10);
  const rawOffset = parseInt(searchParams.get('offset') ?? '', 10);
  const limit = Math.min(
    Math.max(Number.isFinite(rawLimit) ? rawLimit : 20, 1),
    50
  );
  const offset = Math.max(Number.isFinite(rawOffset) ? rawOffset : 0, 0);
  try {
    const data = await searchThreadsApi(cookie, q, limit, offset);
    return NextResponse.json(data);
  } catch (err) {
    if (err instanceof LangGraphApiError) {
      return NextResponse.json({ error: err.detail }, { status: err.status });
    }
    console.error('[langgraph/threads/search GET] unexpected error:', err);
    return NextResponse.json({ error: 'server_error' }, { status: 502 });
  }
}
