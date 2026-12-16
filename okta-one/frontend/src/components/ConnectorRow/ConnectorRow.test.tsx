import { fireEvent, render, screen } from '@testing-library/react';
import { ConnectorRow } from './ConnectorRow';

const isNonInteractive = (el: HTMLElement) =>
  el.getAttribute('aria-disabled') === 'true';

const baseProps: ConnectorRow.Props = {
  connectorId: 'servicenow',
  name: 'ServiceNow',
  description: 'Create support tickets and check their status.',
  isConnected: false,
  isComingSoon: false,
  isConnecting: false,
  onConnect: jest.fn(),
};

describe('ConnectorRow', () => {
  it('calls onConnect when the Connect button is clicked', () => {
    const onConnect = jest.fn();
    render(<ConnectorRow {...baseProps} onConnect={onConnect} />);

    fireEvent.click(screen.getByRole('button', { name: 'Connect' }));

    expect(onConnect).toHaveBeenCalledTimes(1);
  });

  it('shows a disabled Connected button and does not offer a working connect action', () => {
    const onConnect = jest.fn();
    render(<ConnectorRow {...baseProps} isConnected onConnect={onConnect} />);

    const connectedButton = screen.getByRole('button', { name: 'Connected' });
    expect(isNonInteractive(connectedButton)).toBe(true);

    fireEvent.click(connectedButton);
    expect(onConnect).not.toHaveBeenCalled();
    expect(
      screen.queryByRole('button', { name: 'Connect' })
    ).not.toBeInTheDocument();
  });

  it('shows Coming soon text instead of a Connect button', () => {
    render(
      <ConnectorRow
        {...baseProps}
        connectorId="google"
        name="Google Workspace"
        isComingSoon
        onConnect={jest.fn()}
      />
    );

    expect(screen.getByText('Coming soon')).toBeInTheDocument();
    expect(screen.getByText('Google Workspace')).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('shows an error notification when errorMessage is set', () => {
    render(
      <ConnectorRow
        {...baseProps}
        errorMessage="Something went wrong connecting this app. Please try again."
        onConnect={jest.fn()}
      />
    );

    expect(
      screen.getByText(
        'Something went wrong connecting this app. Please try again.'
      )
    ).toBeInTheDocument();
  });

  it('renders skeleton placeholders when loading', () => {
    const { container } = render(
      <ConnectorRow {...baseProps} isLoading onConnect={jest.fn()} />
    );

    expect(
      container.querySelectorAll('.MuiSkeleton-root').length
    ).toBeGreaterThan(0);
    expect(screen.queryByText('ServiceNow')).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Connect' })
    ).not.toBeInTheDocument();
  });

  it('shows a New badge only when isNew is set', () => {
    const { rerender } = render(<ConnectorRow {...baseProps} />);
    expect(screen.queryByText('New')).not.toBeInTheDocument();

    rerender(<ConnectorRow {...baseProps} isNew />);
    expect(screen.getByText('New')).toBeInTheDocument();
  });
});
