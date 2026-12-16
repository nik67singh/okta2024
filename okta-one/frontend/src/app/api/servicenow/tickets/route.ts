import { NextRequest, NextResponse } from 'next/server';
import { ApiError, getServiceNowTickets } from '@/lib/apiClient';

export async function GET(req: NextRequest) {
  const cookie = req.headers.get('cookie') ?? '';
  try {
    const data = await getServiceNowTickets(cookie);
    const tickets: ServiceNowTicket[] = data.tickets.map((t) => ({
      ...t,
      id: t.number,
      domain: t.domain || 'IT',
    }));
    return NextResponse.json({ tickets });
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      return NextResponse.json({ tickets: [], notLinked: true });
    }
    return NextResponse.json({ tickets: [], error: true }, { status: 500 });
  }
}
