import type { ThreadSearchResponse } from '@/lib/searchThreads';

const minutesAgo = (m: number) =>
  new Date(Date.now() - m * 60_000).toISOString();

export const MOCK_RECENTS: RecentChat[] = [
  { id: 'a1b2c3', label: 'Update Firewall Rules', createdAt: minutesAgo(5) },
  { id: 'd4e5f6', label: 'Suspicious Login Alert', createdAt: minutesAgo(180) },
  {
    id: 'g7h8i9',
    label: 'Quarterly IAM Audit',
    createdAt: minutesAgo(60 * 30),
  },
  {
    id: 'j0k1l2',
    label: 'Hardware Key Request',
    createdAt: minutesAgo(60 * 24 * 9),
  },
  {
    id: 'm3n4o5',
    label: 'Revoke Contractor Access',
    createdAt: minutesAgo(60 * 24 * 45),
  },
];

export const MOCK_SEARCH_RESPONSE: ThreadSearchResponse = {
  total: 3,
  results: [
    {
      thread_id: 'a1b2c3',
      title: 'Update Firewall Rules',
      snippet: 'Open port 443 for the new gateway',
      updated_at: minutesAgo(12),
    },
    {
      thread_id: 'p6q7r8',
      title: 'Firewall Audit Findings',
      snippet: 'Rules older than 12 months',
      updated_at: minutesAgo(60 * 26),
    },
    {
      thread_id: 's9t0u1',
      title: 'Rotate Firewall Admin Credentials',
      snippet: 'Quarterly rotation schedule',
      updated_at: minutesAgo(60 * 24 * 14),
    },
  ],
};

export const MOCK_EMPTY_SEARCH_RESPONSE: ThreadSearchResponse = {
  total: 0,
  results: [],
};
