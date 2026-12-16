/**
 * @jest-environment node
 */
import { getThread } from './actions';
import { cookies } from 'next/headers';
import {
  getThreadInterrupt,
  getThreadMessageHistory,
  getThreadMetadata,
} from '@/lib/apiClient';

jest.mock('next/headers', () => ({
  cookies: jest.fn(),
}));

jest.mock('next/navigation', () => ({
  redirect: jest.fn(),
}));

jest.mock('@/lib/apiClient', () => ({
  deleteThread: jest.fn(),
  getAIResponse: jest.fn(),
  getThreadInterrupt: jest.fn(),
  getThreadMessageHistory: jest.fn(),
  getThreadMetadata: jest.fn(),
  postLogout: jest.fn(),
  postNewThread: jest.fn(),
}));

const cookiesMock = cookies as jest.Mock;
const getThreadMetadataMock = getThreadMetadata as jest.Mock;
const getThreadMessageHistoryMock = getThreadMessageHistory as jest.Mock;
const getThreadInterruptMock = getThreadInterrupt as jest.Mock;

describe('getThread action', () => {
  beforeEach(() => {
    jest.clearAllMocks();

    cookiesMock.mockResolvedValue({
      toString: () => 'okta1_session=test-cookie',
    });

    getThreadMetadataMock.mockResolvedValue({ title: 'My Thread' });
    getThreadMessageHistoryMock.mockResolvedValue({
      messages: [
        {
          id: 'm1',
          role: 'human',
          content: 'hello',
          timestamp: '2026-01-01T00:00:00.000Z',
        },
      ],
    });
    getThreadInterruptMock.mockResolvedValue(null);
  });

  it('returns thread id so feedback endpoint can use a real thread id', async () => {
    const result = await getThread('thread-123');

    expect(result).toMatchObject({
      id: 'thread-123',
      title: 'My Thread',
    });
    expect(getThreadMetadataMock).toHaveBeenCalledWith(
      'okta1_session=test-cookie',
      'thread-123'
    );
    expect(getThreadMessageHistoryMock).toHaveBeenCalledWith(
      'okta1_session=test-cookie',
      'thread-123'
    );
  });

  it('still returns a thread when interrupt lookup fails', async () => {
    getThreadInterruptMock.mockRejectedValue(
      new Error('temporary upstream issue')
    );

    await expect(getThread('thread-123')).resolves.toMatchObject({
      id: 'thread-123',
      title: 'My Thread',
      messages: expect.any(Array),
    });
  });
});
