/**
 * Fallback connect flow where okta-one's agent login is not deployed: sends
 * the browser to the Okta One Web sign-in.
 *
 * That login sets the same `okta1_session` cookie as the agent login
 * (`Domain=one.<env>.atko.ai`, so it also reaches this host), and its record
 * supports chat and experiments. It ends on Okta One Web rather than here, so
 * `ConnectOktaResources` opens this route in a new tab and checks the
 * connection again when the user comes back to Studio's tab.
 *
 * `OKTA_ONE_WEB_BASE_URL` is okta-one's web host (e.g. https://one.atko.ai),
 * kept server-side like the proxy's `OKTA_ONE_API_BASE_URL`. Empty disables
 * the fallback.
 */
import { auth } from "@/lib/auth";

function json(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function getOktaOneWebBaseUrl(): string {
  return (process.env.OKTA_ONE_WEB_BASE_URL ?? "").replace(/\/$/, "");
}

export async function GET(): Promise<Response> {
  const session = await auth().catch(() => null);
  if (!session) {
    return json({ error: "not_authenticated" }, 401);
  }

  const base = getOktaOneWebBaseUrl();
  if (!base) {
    return json({ error: "okta_one_not_configured" }, 503);
  }

  // Log labels okta-one's BFF validates against its client registry, kept in
  // step with the headers in the sibling `[...path]` proxy.
  const params = new URLSearchParams({
    client: "studio-web",
    traffic_type: "organic_testers",
  });
  return new Response(null, {
    status: 302,
    headers: {
      Location: `${base}/api/auth/login?${params.toString()}`,
      "Cache-Control": "no-store",
    },
  });
}
