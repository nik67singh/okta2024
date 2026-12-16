import type { Thread } from '../../types';

export const MOCK_THREAD: Thread = {
  id: 'a1b2c3d4e5f6',
  title: 'PTO and Expenses',
  messages: [
    {
      id: 'a1b2c3d4e5f61',
      role: 'human',
      content: 'What is my remaining PTO balance?',
      timestamp: '2026-04-15T09:00:00Z',
    },
    {
      id: 'a1b2c3d4e5f62',
      role: 'ai',
      content:
        'You have 10 days of PTO remaining for this calendar year. Your next accrual of 1.5 days will occur on the 1st of next month.',
      timestamp: '2026-04-15T09:00:05Z',
    },
    {
      id: 'a1b2c3d4e5f63',
      role: 'human',
      content: 'Can I submit an expense report for a team lunch?',
      timestamp: '2026-04-15T09:01:00Z',
    },
  ],
};

export const MOCK_THREAD_WITH_ERROR: Thread = {
  id: 'b2c3d4e5f6g7',
  title: 'Error State',
  messages: [
    {
      id: 'b2c3d4e5f6g71',
      role: 'human',
      content: 'What is my remaining PTO balance?',
      timestamp: '2026-04-15T09:00:00Z',
    },
    {
      id: 'b2c3d4e5f6g72',
      role: 'error',
      content: 'Something went wrong. Please try again.',
      timestamp: '2026-04-15T09:00:05Z',
    },
  ],
};
