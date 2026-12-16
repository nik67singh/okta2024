/**
 * GET /api/auth/me
 *
 * Server-side proxy to FastAPI /api/v1/auth/me.
 * Forwards the session cookie so FastAPI can validate the session.
 *
 * Used by:
 *  - Client components that need to check auth state
 *  - Server components (directly import getMe from apiClient instead)
 */
import { type NextRequest, NextResponse } from 'next/server';
import { getMe, ApiError } from '@/lib/apiClient';

export async function GET(req: NextRequest): Promise<NextResponse> {
  const cookie = req.headers.get('cookie') ?? '';

  try {
    const data = await getMe(cookie);
    return NextResponse.json(data);
  } catch (err) {
    if (err instanceof ApiError) {
      return NextResponse.json(
        { authenticated: false, error: err.detail },
        { status: err.status }
      );
    }
    console.error('[auth/me] Unexpected error:', err);
    return NextResponse.json(
      { authenticated: false, error: 'server_error' },
      { status: 502 }
    );
  }
}
