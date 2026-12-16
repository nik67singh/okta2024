import { render, screen, fireEvent } from '@testing-library/react';
import { Navigation } from './Navigation';
import { SHARED_PROPS } from './data.mock';

describe('Navigation — Try Dex on Slack', () => {
  it('invokes tryDexOnSlackHandler when clicked', () => {
    const tryDexOnSlackHandler = jest.fn();
    render(
      <Navigation
        {...SHARED_PROPS}
        tryDexOnSlackHandler={tryDexOnSlackHandler}
      />
    );

    fireEvent.click(screen.getByText('Try Dex on Slack'));

    expect(tryDexOnSlackHandler).toHaveBeenCalledTimes(1);
  });

  it('always shows the external-link icon, regardless of hover', () => {
    render(<Navigation {...SHARED_PROPS} />);

    const row = screen
      .getByText('Try Dex on Slack')
      .closest('[role="button"]') as HTMLElement;
    const icons = row.querySelectorAll('svg');
    const icon = icons[icons.length - 1];

    expect(icon).toBeVisible();

    fireEvent.mouseEnter(row);
    expect(icon).toBeVisible();

    fireEvent.mouseLeave(row);
    expect(icon).toBeVisible();
  });
});
