import { act, fireEvent, render, screen } from '@testing-library/react';
import { HalloweenLanding } from './HalloweenLanding';
import { LandingView } from './LandingView';
import { FOCUS_COMPOSER_EVENT } from '@/components/UserInput/UserInput';

afterEach(() => jest.restoreAllMocks());

it('keeps the default landing preview unchanged', () => {
  render(<LandingView onSubmit={jest.fn()} submittedPrompt={null} />);
  expect(screen.getByRole('img', { name: 'Dex' })).toBeInTheDocument();
  expect(screen.queryByText('Happy Halloween')).not.toBeInTheDocument();
});

it('keeps the costume while typing and swaps on New Chat without repeating', () => {
  jest.spyOn(Math, 'random').mockReturnValue(0);
  const onSubmit = jest.fn();
  const { rerender } = render(<HalloweenLanding onSubmit={onSubmit} />);
  const avatar = () =>
    screen
      .getByRole('img', { name: /Dex — Halloween/ })
      .getAttribute('aria-label');
  const first = avatar();
  const input = screen.getByPlaceholderText(
    'Ask anything across IT, People, Travel, Expense…'
  );
  fireEvent.change(input, { target: { value: 'Hello Dex' } });
  rerender(<HalloweenLanding onSubmit={onSubmit} />);
  expect(avatar()).toBe(first);
  fireEvent.submit(input.closest('form')!);
  expect(onSubmit).toHaveBeenCalledWith('Hello Dex', expect.anything());
  act(() => window.dispatchEvent(new Event(FOCUS_COMPOSER_EVENT)));
  expect(avatar()).not.toBe(first);
});

it('shows the conversation after submitting from the seasonal variant', () => {
  render(
    <LandingView
      variant="halloween"
      submittedPrompt="Help me with expenses"
      onSubmit={jest.fn()}
    />
  );
  expect(screen.getByText('Help me with expenses')).toBeInTheDocument();
  expect(screen.queryByText('Happy Halloween')).not.toBeInTheDocument();
});
