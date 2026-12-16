'use client';

import {
  createContext,
  FC,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { toSafeNavigationUrl } from '@/lib/safeNavigationUrl';

type InteractionUriMap = MeResponse['interaction_uris'];

const CONSENT_RETRY_MS = 3_000;
const CONSENT_TIMEOUT_MS = 5 * 60_000;
const POPUP_CHECK_MS = 500;

function waitForConsentRetry(
  signal: AbortSignal,
  popup: Window
): Promise<void> {
  return new Promise((resolve, reject) => {
    signal.throwIfAborted();
    const retryAt = Date.now() + CONSENT_RETRY_MS;
    const onAbort = () => {
      window.clearInterval(timer);
      reject(signal.reason);
    };
    const timer = window.setInterval(() => {
      if (!popup.closed && Date.now() < retryAt) return;
      window.clearInterval(timer);
      signal.removeEventListener('abort', onAbort);
      resolve();
    }, POPUP_CHECK_MS);
    signal.addEventListener('abort', onAbort, { once: true });
  });
}

interface ConnectorsContextValue {
  connectors: ConnectorMap;
  interactionUris: InteractionUriMap;
  isRefreshing: boolean;
  // True when the tab/window is backgrounded (hidden or unfocused).
  isWindowHidden: boolean;

  refresh: () => Promise<void>;
  connect: (connectorId: Connector) => Promise<void>;
}

const ConnectorsContext = createContext<ConnectorsContextValue | null>(null);

interface ProviderProps {
  initialConnectors: ConnectorMap;
  initialInteractionUris: InteractionUriMap;
  children: ReactNode;
}

export const ConnectorsProvider: FC<ProviderProps> = ({
  initialConnectors,
  initialInteractionUris,
  children,
}) => {
  const [connectors, setConnectors] = useState<ConnectorMap>(initialConnectors);
  const [interactionUris, setInteractionUris] = useState<InteractionUriMap>(
    initialInteractionUris
  );
  const [isRefreshing, setIsRefreshing] = useState(false);
  const refreshRequestId = useRef(0);
  const pendingLinks = useRef(new Set<AbortController>());
  const [isWindowHidden, setIsWindowHidden] = useState(() =>
    typeof document === 'undefined'
      ? false
      : document.visibilityState === 'hidden' || !document.hasFocus()
  );

  const refresh = useCallback(async () => {
    const requestId = ++refreshRequestId.current;
    setIsRefreshing(true);
    try {
      const res = await fetch('/api/auth/me', { cache: 'no-store' });
      if (!res.ok) return;
      const data = (await res.json()) as MeResponse;
      // A focus refresh started before linking must not overwrite newer state.
      if (requestId !== refreshRequestId.current) return;
      setConnectors(data.connectors ?? {});
      setInteractionUris(data.interaction_uris ?? {});
    } finally {
      if (requestId === refreshRequestId.current) setIsRefreshing(false);
    }
  }, []);

  useEffect(() => {
    const links = pendingLinks.current;
    return () => {
      links.forEach((controller) => controller.abort());
    };
  }, []);

  // Outside an active link attempt, refetch when the tab/window regains focus.
  // `visibilitychange` alone misses switching to another on-screen window
  // (the page stays "visible", just unfocused), so pair it with focus/blur.
  useEffect(() => {
    const onHidden = () => {
      setIsWindowHidden(true);
    };

    const onVisible = () => {
      setIsWindowHidden(false);
      // Background refresh failures should not become unhandled rejections.
      void refresh().catch(() => {});
    };

    const onVisibilityChange = () => {
      if (document.visibilityState === 'hidden') {
        onHidden();
      } else if (document.hasFocus()) {
        onVisible();
      }
    };

    document.addEventListener('visibilitychange', onVisibilityChange);
    window.addEventListener('focus', onVisible);
    window.addEventListener('blur', onHidden);
    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange);
      window.removeEventListener('focus', onVisible);
      window.removeEventListener('blur', onHidden);
    };
  }, [refresh]);

  const connect = useCallback(
    async (connectorId: Connector) => {
      // Open synchronously during the click so browsers do not block it after
      // the link request. A fresh blank window lets us detach its opener before
      // any external content loads while retaining a handle for close detection.
      const popup = window.open(
        'about:blank',
        '_blank',
        'width=600,height=700'
      );
      if (!popup) {
        throw new Error('Popup blocked — please allow popups and try again');
      }
      const controller = new AbortController();
      pendingLinks.current.add(controller);
      const timeout = window.setTimeout(() => {
        controller.abort(
          new Error('Connection timed out — please allow popups and try again')
        );
      }, CONSENT_TIMEOUT_MS);
      let needsRefresh = false;
      let consentOpened = false;

      try {
        popup.opener = null;
        const linkRes = await fetch(`/api/connectors/${connectorId}/link`, {
          method: 'POST',
          signal: controller.signal,
        });
        if (!linkRes.ok) {
          throw new Error(
            `Failed to start link for ${connectorId} (status ${linkRes.status})`
          );
        }
        const link = (await linkRes.json()) as {
          already_connected: boolean;
          interaction_uri: string | null;
        };
        controller.signal.throwIfAborted();

        if (link.already_connected) {
          needsRefresh = true;
          return;
        }
        // The user can cancel even before the initial link request finishes.
        if (popup.closed) return;
        if (!link.interaction_uri) {
          throw new Error(`No interaction_uri returned for ${connectorId}`);
        }

        const safeInteractionUri = toSafeNavigationUrl(link.interaction_uri);
        if (!safeInteractionUri) {
          throw new Error(`Unsafe interaction_uri returned for ${connectorId}`);
        }

        // Navigate from an explicit no-referrer link in the popup. Assigning
        // popup.location from this page would use this page's referrer policy.
        const consentLink = popup.document.createElement('a');
        consentLink.href = safeInteractionUri;
        consentLink.referrerPolicy = 'no-referrer';
        consentLink.rel = 'noreferrer';
        popup.document.body.appendChild(consentLink);
        consentLink.click();
        consentOpened = true;
        needsRefresh = true;

        // Check completion while the popup is open. After it closes, make one
        // final exchange (with the backend's propagation retries) so closing
        // after successful consent is not mistaken for cancellation.
        while (true) {
          controller.signal.throwIfAborted();
          const finalAttempt = popup.closed;
          const completeRes = await fetch(
            `/api/connectors/${connectorId}/link/complete`,
            { method: 'POST', signal: controller.signal }
          );
          if (completeRes.ok) break;
          // 400 means consent has not registered yet (including while the
          // user is still interacting with the popup). Other failures are final.
          if (completeRes.status !== 400) {
            throw new Error(
              `Failed to complete link for ${connectorId} (status ${completeRes.status})`
            );
          }
          // Closing without consent is a normal cancellation, not an error.
          if (finalAttempt) return;
          await waitForConsentRetry(controller.signal, popup);
        }
      } finally {
        window.clearTimeout(timeout);
        pendingLinks.current.delete(controller);
        // Clean up the blank window on setup failure or an already-linked
        // response. The external consent window is controlled by the user.
        if (!consentOpened) popup.close();
        // After completion or a terminal server error, display the actual
        // server state. An aborted attempt must not start another request.
        if (needsRefresh && !controller.signal.aborted) await refresh();
      }
    },
    [refresh]
  );

  return (
    <ConnectorsContext.Provider
      value={{
        connectors,
        interactionUris,
        isRefreshing,
        isWindowHidden,
        refresh,
        connect,
      }}
    >
      {children}
    </ConnectorsContext.Provider>
  );
};

export function useConnectors(): ConnectorsContextValue {
  const ctx = useContext(ConnectorsContext);
  if (!ctx) {
    throw new Error('useConnectors must be used within a ConnectorsProvider');
  }
  return ctx;
}
