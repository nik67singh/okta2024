import { act, fireEvent, render, screen } from '@testing-library/react';
import { Landing } from './Landing';
import { ThreadProvider } from '../_context/ThreadContext';
import { PendingTitleProvider } from '../_context/PendingTitleContext';
import { handleNewThread } from '@/app/actions';

const pushMock = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: pushMock }),
}));

jest.mock('@/app/actions', () => ({
  handleNewThread: jest.fn(),
}));

const handleNewThreadMock = handleNewThread as jest.Mock;

function renderLanding() {
  return render(
    <PendingTitleProvider>
      <ThreadProvider>
        <Landing />
      </ThreadProvider>
    </PendingTitleProvider>
  );
}

beforeEach(() => {
  pushMock.mockReset();
  handleNewThreadMock.mockReset();
});

describe('Landing', () => {
  it('uses the Halloween variant in the product during the campaign', () => {
    jest.useFakeTimers().setSystemTime(new Date('2026-10-20T12:00:00Z'));
    try {
      const { unmount } = renderLanding();
      expect(screen.getByText('Happy Halloween')).toBeInTheDocument();
      unmount();
    } finally {
      jest.useRealTimers();
    }
  });

  it('shows the submitted prompt immediately while the thread is being created', async () => {
    handleNewThreadMock.mockReturnValue(new Promise(() => {}));

    renderLanding();

    const textarea = screen.getByPlaceholderText(
      'Ask anything across IT, People, Travel, Expense…'
    );
    const form = textarea.closest('form') as HTMLFormElement;

    await act(async () => {
      fireEvent.change(textarea, { target: { value: 'my laptop is broken' } });
      fireEvent.submit(form);
    });

    expect(screen.getByText('my laptop is broken')).toBeInTheDocument();
    expect(screen.getByText('Thinking...')).toBeInTheDocument();
    expect(handleNewThreadMock).toHaveBeenCalledWith('my laptop is broken');
    expect(pushMock).not.toHaveBeenCalled();
  });

  it('navigates to the real thread after thread creation succeeds', async () => {
    handleNewThreadMock.mockResolvedValue({ thread_id: 'thread-1' });

    renderLanding();

    const textarea = screen.getByPlaceholderText(
      'Ask anything across IT, People, Travel, Expense…'
    );
    const form = textarea.closest('form') as HTMLFormElement;

    await act(async () => {
      fireEvent.change(textarea, { target: { value: 'hello' } });
      fireEvent.submit(form);
    });

    expect(pushMock).toHaveBeenCalledWith('/thread/thread-1');
  });
});
