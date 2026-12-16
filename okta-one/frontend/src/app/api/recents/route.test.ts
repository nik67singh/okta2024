/**
 * @jest-environment node
 */
import { NextRequest } from 'next/server';
import { GET } from './route';
import * as client from '@/lib/langgraphClient';

jest.mock('@/lib/langgraphClient', () => ({
  listThreads: jest.fn(),
}));

const listThreadsMock = client.listThreads as jest.Mock;

function makeReq(search = ''): NextRequest {
  return new NextRequest(
    `http://test/api/recents${search ? `?${search}` : ''}`,
    { headers: { cookie: 'okta1_session=test' } }
  );
}

function makeThreads(n: number) {
  return Array.from({ length: n }, (_, i) => ({
    thread_id: `t${i}`,
    title: `Thread ${i}`,
  }));
}

describe('GET /api/recents', () => {
  beforeEach(() => jest.clearAllMocks());

  // ── Query parsing & clamping ──────────────────────────────────────────────

  it('uses default limit=20 and offset=0 when params are absent', async () => {
    listThreadsMock.mockResolvedValue({ threads: [] });
    await GET(makeReq());
    expect(listThreadsMock).toHaveBeenCalledWith('okta1_session=test', 20, 0);
  });

  it('passes valid limit and offset to the client', async () => {
    listThreadsMock.mockResolvedValue({ threads: [] });
    await GET(makeReq('limit=10&offset=40'));
    expect(listThreadsMock).toHaveBeenCalledWith('okta1_session=test', 10, 40);
  });

  it('clamps limit to 100', async () => {
    listThreadsMock.mockResolvedValue({ threads: [] });
    await GET(makeReq('limit=999'));
    expect(listThreadsMock).toHaveBeenCalledWith('okta1_session=test', 100, 0);
  });

  it('clamps negative offset to 0', async () => {
    listThreadsMock.mockResolvedValue({ threads: [] });
    await GET(makeReq('offset=-5'));
    expect(listThreadsMock).toHaveBeenCalledWith('okta1_session=test', 20, 0);
  });

  it('falls back to default limit when limit is non-numeric', async () => {
    listThreadsMock.mockResolvedValue({ threads: [] });
    await GET(makeReq('limit=abc'));
    expect(listThreadsMock).toHaveBeenCalledWith('okta1_session=test', 20, 0);
  });

  it('falls back to default offset when offset is non-numeric', async () => {
    listThreadsMock.mockResolvedValue({ threads: [] });
    await GET(makeReq('offset=xyz'));
    expect(listThreadsMock).toHaveBeenCalledWith('okta1_session=test', 20, 0);
  });

  // ── hasMore calculation ───────────────────────────────────────────────────

  it('sets hasMore=true when threads.length equals the requested limit', async () => {
    listThreadsMock.mockResolvedValue({ threads: makeThreads(20) });
    const res = await GET(makeReq());
    expect((await res.json()).hasMore).toBe(true);
  });

  it('sets hasMore=false when threads.length is less than the requested limit', async () => {
    listThreadsMock.mockResolvedValue({ threads: makeThreads(5) });
    const res = await GET(makeReq());
    expect((await res.json()).hasMore).toBe(false);
  });

  it('sets hasMore=false when no threads are returned', async () => {
    listThreadsMock.mockResolvedValue({ threads: [] });
    const res = await GET(makeReq());
    expect((await res.json()).hasMore).toBe(false);
  });

  it('respects a custom limit when calculating hasMore', async () => {
    listThreadsMock.mockResolvedValue({ threads: makeThreads(5) });
    const res = await GET(makeReq('limit=5'));
    expect((await res.json()).hasMore).toBe(true);
  });

  // ── Response shape ────────────────────────────────────────────────────────

  it('maps thread_id → id and title → label', async () => {
    listThreadsMock.mockResolvedValue({
      threads: [{ thread_id: 'abc', title: 'My Chat' }],
    });
    const res = await GET(makeReq());
    const body = await res.json();
    expect(body.recents).toEqual([
      { id: 'abc', label: 'My Chat', status: 'ready' },
    ]);
  });

  it('forwards title_status and created_at when present', async () => {
    listThreadsMock.mockResolvedValue({
      threads: [
        {
          thread_id: 'abc',
          title: 'New conversation',
          title_status: 'pending',
          created_at: '2026-04-23T10:00:00Z',
        },
      ],
    });
    const res = await GET(makeReq());
    const body = await res.json();
    expect(body.recents).toEqual([
      {
        id: 'abc',
        label: 'New conversation',
        status: 'pending',
        createdAt: '2026-04-23T10:00:00Z',
      },
    ]);
  });

  // ── Error handling ────────────────────────────────────────────────────────

  it('returns empty recents and hasMore=false on upstream error', async () => {
    listThreadsMock.mockRejectedValue(new Error('upstream down'));
    const res = await GET(makeReq());
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ recents: [], hasMore: false });
  });
});
