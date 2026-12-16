import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ThinkingSteps } from './ThinkingSteps';
import { fallbackText, manySteps, singleStep } from './data.mock';

describe('ThinkingSteps', () => {
  it.each([undefined, ''])(
    'renders nothing with no steps and fallback %p',
    (fallback) => {
      const { container } = render(
        <ThinkingSteps steps={[]} fallbackText={fallback} />
      );
      expect(container).toBeEmptyDOMElement();
    }
  );

  it('renders all steps in order instead of fallback text', () => {
    render(<ThinkingSteps steps={manySteps} fallbackText={fallbackText} />);
    fireEvent.click(screen.getByRole('button', { name: 'Thinking' }));

    expect(
      screen.getAllByRole('paragraph').map((step) => step.textContent)
    ).toEqual(manySteps.map((step) => step.text));
    expect(screen.queryByText(fallbackText)).not.toBeInTheDocument();
  });

  it('renders fallback text when steps are empty', () => {
    render(<ThinkingSteps steps={[]} fallbackText={fallbackText} />);
    fireEvent.click(screen.getByRole('button', { name: 'Thinking' }));
    expect(screen.getByText(fallbackText)).toBeVisible();
  });

  it('starts collapsed and opens and closes a single-step timeline', async () => {
    render(<ThinkingSteps steps={singleStep} />);
    const toggle = screen.getByRole('button', { name: 'Thinking' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText(singleStep[0].text)).not.toBeInTheDocument();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText(singleStep[0].text)).toBeVisible();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    await waitFor(() => {
      expect(screen.queryByText(singleStep[0].text)).not.toBeInTheDocument();
    });
  });
});
