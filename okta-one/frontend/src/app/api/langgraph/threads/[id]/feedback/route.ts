import { type NextRequest, NextResponse } from 'next/server';
import { submitFeedback, LangGraphApiError } from '@/lib/langgraphClient';

export async function POST(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
): Promise<NextResponse> {
  const { id } = await params;
  const cookie = req.headers.get('cookie') ?? '';
  try {
    const body = await req.json();
    const data = await submitFeedback(cookie, id, body);
    return NextResponse.json(data);
  } catch (err) {
    if (err instanceof LangGraphApiError) {
      return NextResponse.json({ error: err.detail }, { status: err.status });
    }
    console.error('[langgraph/feedback POST] unexpected error:', err);
    return NextResponse.json({ error: 'server_error' }, { status: 502 });
  }
}
