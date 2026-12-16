/**
 * The Okta One connect flow is a top-level redirect: the tab leaves Studio,
 * passes through okta-one's api and Okta, and comes back to the same page with
 * `okta_one=connected` or `okta_one=error` (and `okta_one_reason`) appended.
 * See `app/api/okta-one/connect/route.ts`.
 */
export type ConnectPrompt = "auto" | "login";

export type ConnectOutcome =
  { kind: "connected" } | { kind: "error"; reason: string } | null;

const OUTCOME_PARAMS = ["okta_one", "okta_one_reason"];

/** Reason the connect route reports where okta-one's agent login is not
 * deployed (see `app/api/okta-one/connect/route.ts`). */
export const AGENT_LOGIN_UNAVAILABLE = "agent_login_unavailable";

/** Fallback where the agent login is unavailable: the Okta One Web sign-in,
 * which sets the same session cookie. It ends on Okta One Web, so it opens in
 * a new tab. See `app/api/okta-one/web-login/route.ts`. */
export const OKTA_ONE_WEB_LOGIN_URL = "/api/okta-one/web-login";

/** `auto` lets Okta's sign-on policy decide: silent on an Okta session that
 * satisfies it, Okta's sign-in page otherwise (as in production). `login`
 * always shows the sign-in page, for a retry after a failure. */
export function getOktaOneConnectUrl(
  returnTo: string,
  prompt: ConnectPrompt,
): string {
  const params = new URLSearchParams({ return_to: returnTo, prompt });
  return `/api/okta-one/connect?${params.toString()}`;
}

export function readConnectOutcome(search: string): ConnectOutcome {
  const params = new URLSearchParams(search);
  const outcome = params.get("okta_one");
  if (outcome === "connected") return { kind: "connected" };
  if (outcome === "error") {
    return { kind: "error", reason: params.get("okta_one_reason") ?? "" };
  }
  return null;
}

/** `search` with the outcome parameters removed (leading `?` kept when non-empty). */
export function stripConnectOutcome(search: string): string {
  const params = new URLSearchParams(search);
  OUTCOME_PARAMS.forEach((name) => params.delete(name));
  const rest = params.toString();
  return rest ? `?${rest}` : "";
}

/** Separate so tests can observe navigation; jsdom cannot assign location. */
export function navigateTo(url: string): void {
  window.location.assign(url);
}
