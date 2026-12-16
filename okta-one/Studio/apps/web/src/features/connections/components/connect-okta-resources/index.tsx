"use client";

import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { CheckCircle2, Link2 } from "lucide-react";
import { PaletteSuccessText } from "@okta/odyssey-design-tokens";

import { Button } from "@/components/ui/button";
import { oktaOneApi } from "@/lib/oktaOneApi";
import { connectionsTranslations } from "../../translations";
import {
  AGENT_LOGIN_UNAVAILABLE,
  type ConnectOutcome,
  type ConnectPrompt,
  getOktaOneConnectUrl,
  navigateTo,
  OKTA_ONE_WEB_LOGIN_URL,
  readConnectOutcome,
  stripConnectOutcome,
} from "./connect-url";

/**
 * Set once an automatic redirect has been started in this tab and cleared once
 * okta-one reports a session, so a cookie that never reaches Studio cannot
 * turn page loads into a redirect loop.
 */
export const AUTO_CONNECT_ATTEMPTED_KEY = "okta-one-connect-attempted";

export type Status = "unknown" | "connected" | "disconnected";

export interface ConnectOktaResourcesHandle {
  /**
   * Flip the displayed status back to "disconnected" without waiting for the
   * next `/auth/me` check. For callers whose own okta-one request just failed
   * with a session/authorization error (e.g. a chat send hitting a Dex
   * refresh-token race), so the Connect button reappears instead of a stale
   * "Connected" state.
   */
  markDisconnected: () => void;
}

function readAutoConnectAttempted(): boolean {
  try {
    return window.sessionStorage.getItem(AUTO_CONNECT_ATTEMPTED_KEY) === "1";
  } catch {
    // Storage blocked: treat as already attempted rather than risk a loop.
    return true;
  }
}

function writeAutoConnectAttempted(attempted: boolean): void {
  try {
    if (attempted) {
      window.sessionStorage.setItem(AUTO_CONNECT_ATTEMPTED_KEY, "1");
    } else {
      window.sessionStorage.removeItem(AUTO_CONNECT_ATTEMPTED_KEY);
    }
  } catch {
    // Storage blocked — nothing to record.
  }
}

/** The current page, minus any connect-flow result, to come back to. */
function currentReturnTo(): string {
  const { pathname, search } = window.location;
  return `${pathname}${stripConnectOutcome(search)}`;
}

/**
 * Establishes the caller's okta-one session (and with it their
 * agent-delegation grant) with a top-level redirect: the tab goes through
 * okta-one's api and Okta and comes back to this page with the
 * `okta1_session` cookie set. No iframe is involved, so Okta's framing policy
 * (`frame-ancestors` / Trusted Origins "iFrame embed") does not apply.
 *
 * With `autoConnect` (the default), a page that finds no session redirects
 * once on its own. No Okta prompt is sent, so Okta's sign-on policy decides:
 * where the user's Okta session satisfies it the redirect is silent and takes
 * about a second; where the tenant requires a fresh sign-in (production), Okta
 * shows its sign-in page in this tab. If that fails, the button retries with
 * Okta's sign-in page.
 *
 * Where okta-one's agent login is not deployed, the connect route reports
 * `agent_login_unavailable`. The component then offers the Okta One Web
 * sign-in in a new tab (it ends on Okta One Web, not here); that sets the same
 * session cookie, and the connection is checked again when this tab regains
 * focus. A user already signed in to Okta One Web is connected on the first
 * check and never sees either button.
 */
export const ConnectOktaResources = forwardRef<
  ConnectOktaResourcesHandle,
  {
    /** Fired whenever connection status changes, including the initial
     * "unknown" on mount — lets callers gate features that need the
     * okta-one session (e.g. chat) until it reports "connected". */
    onStatusChange?: (status: Status) => void;
    /** Redirect automatically when no session is found on mount. Turn off
     * where leaving the page would lose the user's unsaved work. */
    autoConnect?: boolean;
    /** Keep the successful connection visually unobtrusive in compact chat
     * shells. Disconnect and failure controls remain visible. */
    hideConnectedStatus?: boolean;
    /** Optional shorter label when this control is rendered in a constrained
     * page-header action area. */
    connectActionLabel?: string;
  }
>(function ConnectOktaResources(
  {
    connectActionLabel,
    onStatusChange,
    autoConnect = true,
    hideConnectedStatus = false,
  } = {},
  ref,
) {
  const [status, setStatus] = useState<Status>("unknown");
  const [redirecting, setRedirecting] = useState(false);
  const [failed, setFailed] = useState(false);
  // The agent login is not deployed here: offer the Okta One Web sign-in.
  const [webLoginFallback, setWebLoginFallback] = useState(false);
  const [webLoginOpened, setWebLoginOpened] = useState(false);
  // Bumped by markDisconnected() so a /auth/me check already in flight cannot
  // resolve "connected" over that authoritative failure.
  const checkEpochRef = useRef(0);
  // The connect-flow result read from the URL on mount; undefined until read.
  const outcomeRef = useRef<ConnectOutcome | undefined>(undefined);

  useEffect(() => {
    onStatusChange?.(status);
  }, [status, onStatusChange]);

  const connect = useCallback((prompt: ConnectPrompt) => {
    setRedirecting(true);
    navigateTo(getOktaOneConnectUrl(currentReturnTo(), prompt));
  }, []);

  useImperativeHandle(
    ref,
    () => ({
      markDisconnected: () => {
        checkEpochRef.current += 1;
        setStatus("disconnected");
      },
    }),
    [],
  );

  useEffect(() => {
    let cancelled = false;

    // Consume the result the connect flow appended, so a reload or a shared
    // link does not replay it. Kept in a ref so a re-run of this effect (e.g.
    // StrictMode's double mount) still sees it after the URL is cleaned.
    if (outcomeRef.current === undefined) {
      outcomeRef.current = readConnectOutcome(window.location.search);
      if (outcomeRef.current) {
        const { pathname, search, hash } = window.location;
        window.history.replaceState(
          window.history.state,
          "",
          `${pathname}${stripConnectOutcome(search)}${hash}`,
        );
      }
    }
    const outcome = outcomeRef.current;

    const epoch = checkEpochRef.current;
    void (async () => {
      let connected = false;
      try {
        // A session alone is not enough: the flow sets the cookie before the
        // Dex (agent delegation) leg, so a failed Dex leg leaves /auth/me at
        // 200 while every chat or eval run would 401. okta-one reports that
        // server-side, so it holds across reloads and remounts too.
        const me = await oktaOneApi.me();
        connected = me.agent_authorized !== false;
      } catch {
        // 428 (no okta-one cookie yet) and any other failure both mean "not usable".
      }
      if (cancelled || checkEpochRef.current !== epoch) return;

      if (connected) {
        writeAutoConnectAttempted(false);
        setStatus("connected");
        return;
      }
      setStatus("disconnected");
      // Coming back from the flow without a usable session — whether it
      // reported an error or a success that did not stick — must not redirect
      // again on its own.
      if (
        outcome?.kind === "error" &&
        outcome.reason === AGENT_LOGIN_UNAVAILABLE
      ) {
        setWebLoginFallback(true);
        return;
      }
      if (outcome) {
        setFailed(true);
        return;
      }
      if (autoConnect && !readAutoConnectAttempted()) {
        writeAutoConnectAttempted(true);
        connect("auto");
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [autoConnect, connect]);

  // After the Okta One Web sign-in opens in another tab, check again each time
  // the user comes back to this one; the cookie it sets also reaches Studio.
  useEffect(() => {
    if (!webLoginOpened || status === "connected") return;
    let cancelled = false;

    const recheck = () => {
      if (document.visibilityState !== "visible") return;
      const epoch = checkEpochRef.current;
      void oktaOneApi
        .me()
        .then((me) => {
          if (cancelled || checkEpochRef.current !== epoch) return;
          if (me.agent_authorized === false) return;
          writeAutoConnectAttempted(false);
          setStatus("connected");
        })
        .catch(() => {
          // Still no usable session: keep offering the sign-in.
        });
    };

    window.addEventListener("focus", recheck);
    document.addEventListener("visibilitychange", recheck);
    return () => {
      cancelled = true;
      window.removeEventListener("focus", recheck);
      document.removeEventListener("visibilitychange", recheck);
    };
  }, [webLoginOpened, status]);

  return (
    <div className="flex flex-col items-end gap-1">
      {status === "connected" && !hideConnectedStatus ? (
        <p
          role="status"
          className="flex items-center gap-2 text-sm font-medium"
          style={{ color: PaletteSuccessText }}
        >
          <CheckCircle2
            className="h-4 w-4"
            aria-hidden="true"
          />
          {connectionsTranslations.connected()}
        </p>
      ) : status === "disconnected" && webLoginFallback ? (
        <>
          <Button
            asChild
            variant="outline"
            size="sm"
          >
            <a
              href={OKTA_ONE_WEB_LOGIN_URL}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => setWebLoginOpened(true)}
              aria-label={connectionsTranslations.webLogin.ariaLabel()}
            >
              <Link2
                className="h-4 w-4"
                aria-hidden="true"
              />
              {connectionsTranslations.webLogin.action()}
            </a>
          </Button>
          {webLoginOpened && (
            <p
              role="status"
              className="text-muted-foreground text-xs"
            >
              {connectionsTranslations.webLogin.hint()}
            </p>
          )}
        </>
      ) : status === "disconnected" ? (
        <Button
          type="button"
          variant="outline"
          size="sm"
          // After a failure, redo the whole login (okta-one + Dex) with Okta's
          // sign-in page rather than repeat the attempt that just failed.
          onClick={() => connect(failed ? "login" : "auto")}
          disabled={redirecting}
          aria-label={connectionsTranslations.connect.ariaLabel()}
        >
          <Link2
            className="h-4 w-4"
            aria-hidden="true"
          />
          {connectActionLabel ?? connectionsTranslations.connect.action()}
        </Button>
      ) : null}

      {failed && status !== "connected" && (
        <p
          role="alert"
          className="text-destructive text-xs"
        >
          {connectionsTranslations.connect.startFailed()}
        </p>
      )}
    </div>
  );
});
