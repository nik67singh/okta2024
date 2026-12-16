import { type NextRequest, NextResponse } from 'next/server';
import { postConnectorLinkComplete, ApiError } from '@/lib/apiClient';

export async function POST(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
): Promise<NextResponse> {
  const { id } = await params;
  const cookie = req.headers.get('cookie') ?? '';
  try {
    const data = await postConnectorLinkComplete(cookie, id);
    return NextResponse.json(data);
  } catch (err) {
    if (err instanceof ApiError) {
      return NextResponse.json({ error: err.detail }, { status: err.status });
    }
    console.error('[connectors/link/complete POST] unexpected error:', err);
    return NextResponse.json({ error: 'server_error' }, { status: 502 });
  }
}
