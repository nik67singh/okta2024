/**
 * Guards the "New Chat" behavior: clicking it must navigate to the landing
 * route AND dispatch FOCUS_COMPOSER_EVENT, so the composer becomes active even
 * when no remount happens (the button lives in the persistent sidebar).
 */
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { Sidebar } from './Sidebar';
import { FOCUS_COMPOSER_EVENT } from '@/components/UserInput/UserInput';

const pushMock = jest.fn();

let mockPendingId: string | null = null;

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: pushMock }),
  usePathname: () => '/',
}));

jest.mock('../_context/PendingTitleContext', () => ({
  usePendingTitle: () => ({
    pendingTitleThreadId: mockPendingId,
    setPendingTitleThreadId: jest.fn(),
  }),
}));

jest.mock('../_context/ConnectorsContext', () => ({
  useConnectors: () => ({
    connectors: { servicenow: { connected: false } },
    interactionUris: { servicenow: 'https://x', workday: 'https://y' },
  }),
}));

jest.mock('@/app/actions', () => ({
  deleteThread: jest.fn(),
}));

const mockGetIsFirstTimeLoggingIn = jest.fn();
const mockGetHasSeenDexOnSlackModal = jest.fn();

jest.mock('@/lib/cookies', () => ({
  getIsFirstTimeLoggingIn: () => mockGetIsFirstTimeLoggingIn(),
  setFirstTimeLoginComplete: jest.fn(),
  getHasSeenDexOnSlackModal: () => mockGetHasSeenDexOnSlackModal(),
  setHasSeenDexOnSlackModal: jest.fn(),
}));

const PENDING_LABEL = 'Loading title\u2026';

type RecentFixture = { id: string; label: string; status?: string };

// Mock fetch so /api/recents returns a chosen fixture, while the pending-title
// poll (/api/langgraph/threads/:id) keeps reporting `pending` — so the loading
// state stays put for the duration of the assertion instead of resolving.
function mockFetch(recents: RecentFixture[]) {
  global.fetch = jest.fn((input: RequestInfo | URL) => {
    const url = String(input);
    if (url.includes('/api/recents')) {
      return Promise.resolve({
        ok: true,
        json: async () => ({ recents, hasMore: false }),
      });
    }
    return Promise.resolve({
      ok: true,
      json: async () => ({ title_status: 'pending' }),
    });
  }) as unknown as typeof fetch;
}

beforeEach(() => {
  pushMock.mockReset();
  mockPendingId = null;
  mockFetch([]);
  // Default to "neither onboarding modal is due" so tests unrelated to
  // modal sequencing aren't affected by it.
  mockGetIsFirstTimeLoggingIn.mockReturnValue(false);
  mockGetHasSeenDexOnSlackModal.mockReturnValue(true);
});

const user = {
  email: 'a@b.com',
  name: 'Aria',
} as unknown as MeResponse['user'];

describe('Sidebar — New Chat', () => {
  it('navigates to "/" and dispatches the focus-composer event', async () => {
    render(<Sidebar logoutHandler={jest.fn()} user={user} />);

    const newChat = await screen.findByText('New Chat');
    const focusListener = jest.fn();
    window.addEventListener(FOCUS_COMPOSER_EVENT, focusListener);

    fireEvent.click(newChat);

    expect(pushMock).toHaveBeenCalledWith('/');
    expect(focusListener).toHaveBeenCalledTimes(1);

    window.removeEventListener(FOCUS_COMPOSER_EVENT, focusListener);
    await waitFor(() => expect(global.fetch).toHaveBeenCalled());
  });
});

describe('Sidebar — pending title loading state', () => {
  it('shows the loading label for a recent returned with status "pending"', async () => {
    mockFetch([{ id: 't1', label: 'New conversation', status: 'pending' }]);

    render(<Sidebar logoutHandler={jest.fn()} user={user} />);

    expect(await screen.findByText(PENDING_LABEL)).toBeInTheDocument();
  });

  it('does NOT show the loading label once the recent is "ready"', async () => {
    mockFetch([{ id: 't1', label: 'Reset a password', status: 'ready' }]);

    render(<Sidebar logoutHandler={jest.fn()} user={user} />);

    expect(
      (await screen.findAllByText('Reset a password'))[0]
    ).toBeInTheDocument();
    expect(screen.queryByText(PENDING_LABEL)).not.toBeInTheDocument();
  });

  it('shows the loading label optimistically for a just-created thread absent from recents', async () => {
    // recents is empty, but a thread was just created — the optimistic id alone
    // must surface the loading state.
    mockPendingId = 'brand-new-thread';
    mockFetch([]);

    render(<Sidebar logoutHandler={jest.fn()} user={user} />);

    expect(await screen.findByText(PENDING_LABEL)).toBeInTheDocument();
  });
});

describe('Sidebar — onboarding modal sequencing', () => {
  it('shows only the welcome modal for a first-time user, not Dex on Slack', async () => {
    mockGetIsFirstTimeLoggingIn.mockReturnValue(true);
    mockGetHasSeenDexOnSlackModal.mockReturnValue(false);

    render(<Sidebar logoutHandler={jest.fn()} user={user} />);

    expect(await screen.findByText('Your new teammate.')).toBeInTheDocument();
    expect(screen.queryByText('Dex now in Slack')).not.toBeInTheDocument();
  });

  it('shows the Dex on Slack modal after the welcome modal is dismissed', async () => {
    mockGetIsFirstTimeLoggingIn.mockReturnValue(true);
    mockGetHasSeenDexOnSlackModal.mockReturnValue(false);

    render(<Sidebar logoutHandler={jest.fn()} user={user} />);

    const closeWelcome = await screen.findByLabelText('Close');
    fireEvent.click(closeWelcome);

    expect(await screen.findByText('Dex now in Slack')).toBeInTheDocument();
  });

  it('shows only the Dex on Slack modal for a returning user who has not seen it', async () => {
    mockGetIsFirstTimeLoggingIn.mockReturnValue(false);
    mockGetHasSeenDexOnSlackModal.mockReturnValue(false);

    render(<Sidebar logoutHandler={jest.fn()} user={user} />);

    expect(await screen.findByText('Dex now in Slack')).toBeInTheDocument();
    expect(screen.queryByText('Your new teammate.')).not.toBeInTheDocument();
  });

  it('shows neither modal for a returning user who has seen Dex on Slack', async () => {
    mockGetIsFirstTimeLoggingIn.mockReturnValue(false);
    mockGetHasSeenDexOnSlackModal.mockReturnValue(true);

    render(<Sidebar logoutHandler={jest.fn()} user={user} />);
    await screen.findByText('New Chat');

    expect(screen.queryByText('Your new teammate.')).not.toBeInTheDocument();
    expect(screen.queryByText('Dex now in Slack')).not.toBeInTheDocument();
  });
});
