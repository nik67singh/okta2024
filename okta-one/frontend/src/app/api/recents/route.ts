import { NextRequest, NextResponse } from 'next/server';
import { listThreads } from '@/lib/langgraphClient';

export async function GET(req: NextRequest) {
  const cookie = req.headers.get('cookie') ?? '';
  const { searchParams } = req.nextUrl;
  const rawLimit = parseInt(searchParams.get('limit') ?? '', 10);
  const rawOffset = parseInt(searchParams.get('offset') ?? '', 10);
  const limit = Math.min(Number.isFinite(rawLimit) ? rawLimit : 20, 100);
  const offset = Math.max(Number.isFinite(rawOffset) ? rawOffset : 0, 0);
  try {
    const { threads } = await listThreads(cookie, limit, offset);
    const recents: RecentChat[] = threads.map((t) => ({
      id: t.thread_id,
      label: t.title,
      status: t.title_status ?? 'ready',
      createdAt: t.created_at,
    }));
    const hasMore = threads.length === limit;
    return NextResponse.json({ recents, hasMore });
  } catch {
    return NextResponse.json({ recents: [], hasMore: false });
  }
}
