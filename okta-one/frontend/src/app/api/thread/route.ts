import { NextResponse } from 'next/server';

// Thread data is loaded server-side via the getThread() action in actions.ts.
// This route is kept for potential future use but is not called by any component.
export async function GET() {
  return NextResponse.json({ thread: null }, { status: 404 });
}
