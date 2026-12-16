import { fireEvent, render, screen } from '@testing-library/react';
import { ConnectApps } from './ConnectApps';
import { useConnectors } from '../_context/ConnectorsContext';

const isNonInteractive = (el: HTMLElement) =>
  el.getAttribute('aria-disabled') === 'true';

jest.mock('../_context/ConnectorsContext', () => ({
  useConnectors: jest.fn(),
}));

const useConnectorsMock = useConnectors as jest.Mock;

function mockConnectors(
  connectors: Partial<ConnectorMap>,
  connect: jest.Mock = jest.fn(),
  interactionUris: Record<string, string> = {
    servicenow: 'https://snow.example/consent',
    workday: 'https://workday.example/consent',
  }
) {
  useConnectorsMock.mockReturnValue({
    connectors,
    interactionUris,
    isRefreshing: false,
    isWindowHidden: false,
    refresh: jest.fn(),
    connect,
  });
}

describe('ConnectApps', () => {
  afterEach(() => {
    useConnectorsMock.mockReset();
  });

  it('renders a row for every connector', () => {
    mockConnectors({ servicenow: { connected: false } });

    render(<ConnectApps />);

    expect(screen.getByText('ServiceNow')).toBeInTheDocument();
    expect(screen.getByText('Workday')).toBeInTheDocument();
    expect(screen.queryByText('Google Workspace')).not.toBeInTheDocument();
    expect(screen.queryByText('Jira')).not.toBeInTheDocument();
  });

  it('hides a connector with no interaction_uri unless already connected', () => {
    mockConnectors({ servicenow: { connected: false } }, jest.fn(), {
      servicenow: 'https://snow.example/consent',
    });

    render(<ConnectApps />);

    expect(screen.getByText('ServiceNow')).toBeInTheDocument();
    expect(screen.queryByText('Workday')).not.toBeInTheDocument();
    expect(screen.getByText('0 of 1 connected')).toBeInTheDocument();
  });

  it('keeps an already-connected connector visible without an interaction_uri', () => {
    mockConnectors({ workday: { connected: true } }, jest.fn(), {});

    render(<ConnectApps />);

    expect(screen.getByText('Workday')).toBeInTheDocument();
    expect(screen.getByText('1 of 1 connected')).toBeInTheDocument();
  });

  it('connects servicenow when its Connect button is clicked', () => {
    const connect = jest.fn().mockResolvedValue(undefined);
    mockConnectors({ servicenow: { connected: false } }, connect);

    render(<ConnectApps />);

    fireEvent.click(screen.getAllByRole('button', { name: 'Connect' })[0]);

    expect(connect).toHaveBeenCalledWith('servicenow');
  });

  it('lets workday be connected like servicenow', () => {
    const connect = jest.fn().mockResolvedValue(undefined);
    mockConnectors(
      { servicenow: { connected: false }, workday: { connected: false } },
      connect
    );

    render(<ConnectApps />);

    expect(screen.queryByText('Coming soon')).not.toBeInTheDocument();
    fireEvent.click(screen.getAllByRole('button', { name: 'Connect' })[1]);

    expect(connect).toHaveBeenCalledWith('workday');
  });

  it('shows the connected count out of all listed connectors', () => {
    mockConnectors({ servicenow: { connected: true } });

    render(<ConnectApps />);

    expect(screen.getByText('1 of 2 connected')).toBeInTheDocument();
  });

  it('shows 0 of 2 connected when nothing is connected', () => {
    mockConnectors({ servicenow: { connected: false } });

    render(<ConnectApps />);

    expect(screen.getByText('0 of 2 connected')).toBeInTheDocument();
  });

  it('shows an error message when connect fails', async () => {
    const connect = jest.fn().mockRejectedValue(new Error('boom'));
    mockConnectors({ servicenow: { connected: false } }, connect);

    render(<ConnectApps />);

    fireEvent.click(screen.getAllByRole('button', { name: 'Connect' })[0]);

    expect(
      await screen.findByText(
        'Something went wrong connecting this app. Please try again.'
      )
    ).toBeInTheDocument();
  });
});
