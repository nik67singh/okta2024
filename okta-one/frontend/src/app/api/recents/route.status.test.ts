/**
 * @jest-environment node
 *
 * Guard tests for the recents route forwarding the persisted title-generation
 * status to the sidebar. The shimmer/loading state is driven off this field, so
 * the route must surface `title_status` (as `status`) and `created_at` (as
 * `createdAt`) — defaulting `status` to `ready` for legacy threads.
 *
 * Written before the fix (TDD): against the un-patched route these fail because
 * it only maps `{ id, label }`.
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

describe('GET /api/recents — title status passthrough', () => {
  beforeEach(() => jest.clearAllMocks());

  it('maps title_status → status and created_at → createdAt', async () => {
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

  it('defaults status to "ready" when title_status is absent (legacy thread)', async () => {
    listThreadsMock.mockResolvedValue({
      threads: [{ thread_id: 'abc', title: 'Old Thread' }],
    });

    const res = await GET(makeReq());
    const body = await res.json();

    expect(body.recents[0].status).toBe('ready');
  });
});
