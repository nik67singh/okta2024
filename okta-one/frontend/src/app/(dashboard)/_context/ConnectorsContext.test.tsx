import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from '@testing-library/react';
import { ReactNode, useEffect } from 'react';
import { ConnectorsProvider, useConnectors } from './ConnectorsContext';
import { ConnectApps } from '../_components/ConnectApps';

const OPEN_POPUP = jest.fn();
const NAVIGATE_POPUP = jest.fn();

const isNonInteractive = (el: HTMLElement) =>
  el.getAttribute('aria-disabled') === 'true';

describe('ConnectorsContext', () => {
  const initialConnectors: ConnectorMap = {
    google: { connected: false },
    jira: { connected: false },
    servicenow: { connected: false },
    workday: { connected: false },
  };
  const connectedConnectors: ConnectorMap = {
    ...initialConnectors,
    servicenow: { connected: true },
  };
  const initialInteractionUris: MeResponse['interaction_uris'] = {
    servicenow: 'https://snow.example/consent',
    workday: 'https://workday.example/consent',
  };
  const linkResponse = {
    ok: true,
    json: async () => ({
      already_connected: false,
      interaction_uri: 'https://okta.com/connect',
    }),
  };
  const meResponse = (connectors = connectedConnectors) => ({
    ok: true,
    json: async () => ({
      connectors,
      interaction_uris: initialInteractionUris,
    }),
  });

  let context: ReturnType<typeof useConnectors>;
  let popup: {
    closed: boolean;
    opener: Window | null;
    document: Document;
    close: jest.Mock;
  };

  beforeEach(() => {
    jest.useFakeTimers();
    OPEN_POPUP.mockReset();
    NAVIGATE_POPUP.mockReset();
    jest
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(NAVIGATE_POPUP);
    popup = {
      closed: false,
      opener: window,
      document: document.implementation.createHTMLDocument(),
      close: jest.fn(() => {
        popup.closed = true;
      }),
    };
    OPEN_POPUP.mockReturnValue(popup);
    jest.spyOn(document, 'hasFocus').mockReturnValue(true);
    jest.spyOn(window, 'open').mockImplementation(OPEN_POPUP);
    global.fetch = jest.fn();
  });

  afterEach(() => {
    cleanup();
    jest.useRealTimers();
    jest.restoreAllMocks();
  });

  function TestHarness() {
    const value = useConnectors();
    useEffect(() => {
      context = value;
    }, [value]);
    return (
      <span data-testid="status">
        {value.connectors.servicenow?.connected ? 'Connected' : 'Disconnected'}
      </span>
    );
  }

  function renderProvider(children: ReactNode = <TestHarness />) {
    return render(
      <ConnectorsProvider
        initialConnectors={initialConnectors}
        initialInteractionUris={initialInteractionUris}
      >
        {children}
      </ConnectorsProvider>
    );
  }

  it('reports a genuinely blocked popup without starting a link request', async () => {
    OPEN_POPUP.mockReturnValue(null);
    renderProvider();

    await act(async () => {
      await expect(context.connect('servicenow')).rejects.toThrow(
        'Popup blocked'
      );
    });

    expect(global.fetch).not.toHaveBeenCalled();
    expect(jest.getTimerCount()).toBe(0);
  });

  it('re-enables Connect without an error when the user closes the consent popup', async () => {
    const fetchMock = global.fetch as jest.Mock;
    fetchMock
      .mockResolvedValueOnce(linkResponse)
      .mockResolvedValueOnce({ ok: false, status: 400 })
      .mockResolvedValueOnce({ ok: false, status: 400 })
      .mockResolvedValueOnce(meResponse(initialConnectors));
    renderProvider(<ConnectApps />);
    const connectButton = screen.getAllByRole('button', { name: 'Connect' })[0];

    await act(async () => {
      fireEvent.click(connectButton);
    });
    expect(isNonInteractive(connectButton)).toBe(true);

    await act(async () => {
      popup.closed = true;
      await jest.advanceTimersByTimeAsync(500);
    });

    expect(isNonInteractive(connectButton)).toBe(false);
    expect(screen.getByText('0 of 2 connected')).toBeInTheDocument();
    expect(screen.queryByText(/Something went wrong/)).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(4);
    expect(jest.getTimerCount()).toBe(0);

    // A cancelled attempt must not keep polling in the background.
    await jest.advanceTimersByTimeAsync(6_000);
    expect(fetchMock).toHaveBeenCalledTimes(4);
  });

  it('still records consent completed just before the popup closes', async () => {
    (global.fetch as jest.Mock)
      .mockResolvedValueOnce(linkResponse)
      .mockResolvedValueOnce({ ok: false, status: 400 })
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce(meResponse());
    renderProvider();
    let connection: Promise<void>;
    await act(async () => {
      connection = context.connect('servicenow');
    });

    await act(async () => {
      popup.closed = true;
      await jest.advanceTimersByTimeAsync(500);
      await connection;
    });

    expect(screen.getByTestId('status')).toHaveTextContent('Connected');
    expect(jest.getTimerCount()).toBe(0);
  });

  it('does not navigate or poll if the blank popup closes during the link request', async () => {
    let resolveLink: (response: typeof linkResponse) => void;
    (global.fetch as jest.Mock).mockReturnValueOnce(
      new Promise((resolve) => {
        resolveLink = resolve;
      })
    );
    renderProvider();
    let connection: Promise<void>;
    await act(async () => {
      connection = context.connect('servicenow');
    });

    await act(async () => {
      popup.closed = true;
      resolveLink(linkResponse);
      await connection;
    });

    expect(NAVIGATE_POPUP).not.toHaveBeenCalled();
    expect(global.fetch).toHaveBeenCalledTimes(1);
    expect(jest.getTimerCount()).toBe(0);
  });

  it('blocks unsafe interaction_uri values', async () => {
    (global.fetch as jest.Mock).mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        already_connected: false,
        interaction_uri: 'javascript:alert(1)',
      }),
    });
    renderProvider();

    await act(async () => {
      await expect(context.connect('servicenow')).rejects.toThrow(
        'Unsafe interaction_uri returned for servicenow'
      );
    });

    expect(NAVIGATE_POPUP).not.toHaveBeenCalled();
    expect(popup.close).toHaveBeenCalled();
  });

  it('updates shared state while the popup is open, with opener isolation', async () => {
    NAVIGATE_POPUP.mockImplementation(() => {
      expect(popup.opener).toBeNull();
      const link = popup.document.querySelector('a');
      expect(link?.href).toBe('https://okta.com/connect');
      expect(link?.referrerPolicy).toBe('no-referrer');
      expect(link?.rel).toBe('noreferrer');
    });
    const fetchMock = global.fetch as jest.Mock;
    fetchMock
      .mockResolvedValueOnce(linkResponse)
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce(meResponse());
    renderProvider();

    await act(async () => {
      await context.connect('servicenow');
    });

    expect(OPEN_POPUP).toHaveBeenCalledWith(
      'about:blank',
      '_blank',
      'width=600,height=700'
    );
    expect(NAVIGATE_POPUP).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      '/api/connectors/servicenow/link/complete',
      { method: 'POST', signal: expect.any(AbortSignal) }
    );
    expect(screen.getByTestId('status')).toHaveTextContent('Connected');
    expect(jest.getTimerCount()).toBe(0);
  });

  it('keeps checking while consent is pending, then refreshes after completion', async () => {
    const fetchMock = global.fetch as jest.Mock;
    fetchMock
      .mockResolvedValueOnce(linkResponse)
      .mockResolvedValueOnce({ ok: false, status: 400 })
      .mockResolvedValueOnce({ ok: false, status: 400 })
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce(meResponse());
    renderProvider();
    let connection: Promise<void>;
    await act(async () => {
      connection = context.connect('servicenow');
    });
    expect(screen.getByTestId('status')).toHaveTextContent('Disconnected');

    await act(async () => {
      await jest.advanceTimersByTimeAsync(6_000);
      await connection;
    });

    expect(screen.getByTestId('status')).toHaveTextContent('Connected');
    expect(fetchMock).toHaveBeenCalledTimes(5);
    expect(jest.getTimerCount()).toBe(0);
  });

  it('closes the blank popup if the tool is already connected', async () => {
    (global.fetch as jest.Mock)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ already_connected: true }),
      })
      .mockResolvedValueOnce(meResponse());
    renderProvider();

    await act(async () => {
      await context.connect('servicenow');
    });

    expect(NAVIGATE_POPUP).not.toHaveBeenCalled();
    expect(popup.close).toHaveBeenCalled();
    expect(screen.getByTestId('status')).toHaveTextContent('Connected');
  });

  it('surfaces terminal completion failures and stops retrying', async () => {
    const fetchMock = global.fetch as jest.Mock;
    fetchMock
      .mockResolvedValueOnce(linkResponse)
      .mockResolvedValueOnce({ ok: false, status: 502 })
      .mockResolvedValueOnce(meResponse(initialConnectors));
    renderProvider();

    await act(async () => {
      await expect(context.connect('servicenow')).rejects.toThrow(
        'Failed to complete link for servicenow (status 502)'
      );
    });

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(screen.getByTestId('status')).toHaveTextContent('Disconnected');
    expect(jest.getTimerCount()).toBe(0);
  });

  it('times out when consent never completes', async () => {
    const fetchMock = global.fetch as jest.Mock;
    fetchMock
      .mockResolvedValueOnce(linkResponse)
      .mockResolvedValue({ ok: false, status: 400 });
    renderProvider();
    let failure: Promise<unknown>;
    await act(async () => {
      failure = context.connect('servicenow').catch((error) => error);
    });

    await act(async () => {
      await jest.advanceTimersByTimeAsync(5 * 60_000);
      expect(await failure).toEqual(
        new Error('Connection timed out — please allow popups and try again')
      );
    });

    const requestCount = fetchMock.mock.calls.length;
    await jest.advanceTimersByTimeAsync(60_000);
    expect(fetchMock).toHaveBeenCalledTimes(requestCount);
    expect(jest.getTimerCount()).toBe(0);
  });

  it('cancels a pending retry when the provider unmounts', async () => {
    const fetchMock = global.fetch as jest.Mock;
    fetchMock
      .mockResolvedValueOnce(linkResponse)
      .mockResolvedValue({ ok: false, status: 400 });
    const { unmount } = renderProvider();
    let failure: Promise<unknown>;
    await act(async () => {
      failure = context.connect('servicenow').catch((error) => error);
    });

    await act(async () => {
      unmount();
      expect(await failure).toMatchObject({ name: 'AbortError' });
    });

    expect(fetchMock.mock.calls[1][1].signal.aborted).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(jest.getTimerCount()).toBe(0);
  });

  it.each(['link', 'link/complete'])(
    'aborts an in-flight %s request when the provider unmounts',
    async (endpoint) => {
      const fetchMock = global.fetch as jest.Mock;
      fetchMock.mockImplementation((url, { signal }) => {
        if (url !== `/api/connectors/servicenow/${endpoint}`) {
          return Promise.resolve(linkResponse);
        }
        return new Promise((_, reject) => {
          signal.addEventListener('abort', () => reject(signal.reason), {
            once: true,
          });
        });
      });
      const { unmount } = renderProvider();
      let failure: Promise<unknown>;
      await act(async () => {
        failure = context.connect('servicenow').catch((error) => error);
      });

      await act(async () => {
        unmount();
        expect(await failure).toMatchObject({ name: 'AbortError' });
      });

      if (endpoint === 'link') {
        expect(NAVIGATE_POPUP).not.toHaveBeenCalled();
        expect(popup.close).toHaveBeenCalled();
      }
      expect(jest.getTimerCount()).toBe(0);
    }
  );

  it('ignores a stale focus refresh that finishes after the connection refresh', async () => {
    const fetchMock = global.fetch as jest.Mock;
    let resolveStaleRefresh: (response: ReturnType<typeof meResponse>) => void;
    fetchMock
      .mockReturnValueOnce(
        new Promise((resolve) => {
          resolveStaleRefresh = resolve;
        })
      )
      .mockResolvedValueOnce(linkResponse)
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce(meResponse());
    renderProvider();

    await act(async () => {
      window.dispatchEvent(new Event('focus'));
      await context.connect('servicenow');
    });
    expect(screen.getByTestId('status')).toHaveTextContent('Connected');

    await act(async () => {
      resolveStaleRefresh(meResponse(initialConnectors));
    });
    expect(screen.getByTestId('status')).toHaveTextContent('Connected');
  });
});
