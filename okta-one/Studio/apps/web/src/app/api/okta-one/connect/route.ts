/**
 * Top-level entry point of the Okta One ("Dex") connect flow.
 *
 * The browser navigates here (never fetches); this 302s to okta-one's
 * agent login (`/api/v1/auth/agent/login`) as the registered
 * `studio-web` client. That signs the browser in to the Dex agent client
 * directly — no okta-one app login — and okta-one's
 * `/api/v1/auth/agent/callback` sets `okta1_session`
 * (`Domain=one.<env>.atko.ai`, so it also reaches this host) and sends the
 * browser back to `return_to` with `okta_one=connected` or `okta_one=error`.
 *
 * This replaces a hidden-iframe login: Okta refuses to be framed unless the org
 * trusts Studio's origin for iFrame embedding, and in a top-level window that
 * policy does not apply at all.
 *
 * Lives on Studio's origin so okta-one's api host stays server-side config
 * (`OKTA_ONE_API_BASE_URL`, as for the proxy beside it) rather than a
 * `NEXT_PUBLIC_` value in the bundle.
 *
 * The sign-in page also sends the browser here right after the Studio login
 * (`from=signin`), so the Dex step follows it the way it follows the Okta One
 * Web login. That hop only connects where `OKTA_ONE_CONNECT_ON_SIGNIN` is on;
 * elsewhere okta-one's agent login may not exist, so the browser goes straight
 * to `return_to`. With the flag on, every sign-in depends on that login: if it
 * is not deployed, or the Dex app lacks its redirect URI, Okta shows an error
 * page and the sign-in stops there. Turn the flag on only where it is live.
 */
import type { NextRequest } from "next/server";
import { auth } from "@/lib/auth";
import { toSafeNavigationUrl } from "@/lib/safe-navigation-url";

const PROMPTS = new Set(["auto", "none", "login"]);
// Kept in step with AGENT_LOGIN_UNAVAILABLE in connect-okta-resources/connect-url.ts.
const AGENT_LOGIN_UNAVAILABLE = "agent_login_unavailable";

function json(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** A relative Location keeps the browser on whatever public host it used. */
function redirect(location: string): Response {
  return new Response(null, {
    status: 302,
    headers: { Location: location, "Cache-Control": "no-store" },
  });
}

/** A path that stays on this host: one leading slash, never `//` or `/\`. */
function isSameHostPath(path: string): boolean {
  return (
    path.startsWith("/") && !path.startsWith("//") && !path.startsWith("/\\")
  );
}

/**
 * Root-relative paths only — okta-one resolves them against Studio's origin.
 * Returned in URL-normalized form and checked again after normalizing, since
 * dot segments can collapse an accepted path into a protocol-relative one
 * (`/.//evil.example/` normalizes to `//evil.example/`).
 */
function safeReturnTo(raw: string | null): string | null {
  const value = raw ?? "/";
  if (!value.startsWith("/")) return null;
  if (!toSafeNavigationUrl(value, { allowRootRelative: true })) return null;
  const url = new URL(value, "http://studio.invalid");
  const normalized = `${url.pathname}${url.search}${url.hash}`;
  return isSameHostPath(normalized) ? normalized : null;
}

function withOutcome(returnTo: string, reason: string): string {
  const url = new URL(returnTo, "http://studio.invalid");
  url.searchParams.set("okta_one", "error");
  url.searchParams.set("okta_one_reason", reason);
  return `${url.pathname}${url.search}`;
}

export async function GET(request: NextRequest): Promise<Response> {
  const session = await auth().catch(() => null);
  if (!session) {
    return json({ error: "not_authenticated" }, 401);
  }

  const { searchParams } = request.nextUrl;
  const returnTo = safeReturnTo(searchParams.get("return_to"));
  if (!returnTo) {
    return json({ error: "invalid_return_to" }, 400);
  }
  const prompt = searchParams.get("prompt") ?? "auto";
  if (!PROMPTS.has(prompt)) {
    return json({ error: "invalid_prompt" }, 400);
  }
  // OKTA_ONE_CONNECT_ON_SIGNIN is set only where okta-one's agent login
  // exists. Elsewhere its login route answers 404, so never send the browser
  // there: after sign-in, go straight to the page; from the Connect button,
  // come back with `agent_login_unavailable`, for which the page offers the
  // Okta One Web sign-in (the sibling `web-login` route) instead.
  const agentLoginAvailable = process.env.OKTA_ONE_CONNECT_ON_SIGNIN === "true";
  if (!agentLoginAvailable) {
    return searchParams.get("from") === "signin"
      ? redirect(returnTo)
      : redirect(withOutcome(returnTo, AGENT_LOGIN_UNAVAILABLE));
  }

  const base = (process.env.OKTA_ONE_API_BASE_URL ?? "").replace(/\/$/, "");
  if (!base) {
    return redirect(withOutcome(returnTo, "not_configured"));
  }

  // Must match a client in okta-one's AGENT_AUTH_CLIENTS (and the tag in the
  // sibling proxy's X-Okta-One-Client header).
  const params = new URLSearchParams({
    client: "studio-web",
    return_to: returnTo,
    prompt,
  });
  return redirect(`${base}/api/v1/auth/agent/login?${params.toString()}`);
}
