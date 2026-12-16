/**
 * Behavior guards for the composer:
 *  - it focuses on mount (so a fresh "New chat" view is ready to type),
 *  - it re-focuses when it goes from busy (streaming) back to idle,
 *  - it focuses in response to the FOCUS_COMPOSER_EVENT (the New Chat button
 *    lives in the persistent sidebar and may not remount this input),
 *  - it does not focus while disabled, and
 *  - it blocks submission while disabled (no double-sends mid-stream).
 *
 * requestAnimationFrame is stubbed to run synchronously so focus assertions are
 * deterministic.
 */
import { render, screen, fireEvent, act } from '@testing-library/react';
import { UserInput, FOCUS_COMPOSER_EVENT } from './UserInput';

beforeEach(() => {
  jest
    .spyOn(window, 'requestAnimationFrame')
    .mockImplementation((cb: FrameRequestCallback) => {
      cb(0);
      return 0;
    });
});

afterEach(() => {
  jest.restoreAllMocks();
});

function setup(props: Partial<React.ComponentProps<typeof UserInput>> = {}) {
  const onSubmit = jest.fn();
  const utils = render(
    <UserInput onSubmit={onSubmit} placeholder="Ask me" {...props} />
  );
  const textarea = screen.getByPlaceholderText('Ask me') as HTMLTextAreaElement;
  const form = utils.container.querySelector('form') as HTMLFormElement;
  return { onSubmit, textarea, form, ...utils };
}

describe('UserInput — focus management', () => {
  it('focuses the textarea on mount', () => {
    const { textarea } = setup();
    expect(textarea).toHaveFocus();
  });

  it('does not focus on mount while disabled', () => {
    const { textarea } = setup({ disabled: true });
    expect(textarea).not.toHaveFocus();
  });

  it('re-focuses when it transitions from disabled (busy) to enabled (idle)', () => {
    const { textarea, rerender } = setup({ disabled: true });
    expect(textarea).not.toHaveFocus();
    rerender(<UserInput onSubmit={jest.fn()} placeholder="Ask me" />);
    expect(textarea).toHaveFocus();
  });

  it('focuses when the FOCUS_COMPOSER_EVENT is dispatched', () => {
    const { textarea } = setup();
    act(() => textarea.blur());
    expect(textarea).not.toHaveFocus();
    act(() => window.dispatchEvent(new Event(FOCUS_COMPOSER_EVENT)));
    expect(textarea).toHaveFocus();
  });
});

describe('UserInput — submission guard', () => {
  it('disables the textarea while busy', () => {
    const { textarea } = setup({ disabled: true });
    expect(textarea).toBeDisabled();
  });

  it('submits the typed prompt when enabled', () => {
    const { onSubmit, textarea, form } = setup();
    fireEvent.change(textarea, { target: { value: 'hello there' } });
    fireEvent.submit(form);
    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit.mock.calls[0][0]).toBe('hello there');
  });

  it('does NOT submit while disabled (streaming)', () => {
    const { onSubmit, textarea, form } = setup({ disabled: true });
    fireEvent.change(textarea, { target: { value: 'hello there' } });
    fireEvent.submit(form);
    expect(onSubmit).not.toHaveBeenCalled();
  });
});
