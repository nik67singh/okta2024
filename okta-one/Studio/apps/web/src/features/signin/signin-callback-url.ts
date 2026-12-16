/**
 * Where NextAuth sends the browser once the Studio login completes.
 *
 * It goes through `/api/okta-one/connect` first, so the Okta One (Dex) agent
 * login follows the Studio login the way the Dex step follows the Okta One Web
 * login. `from=signin` lets that route skip straight to `returnTo` where the
 * agent login is not set up, so the Studio sign-in itself never depends on it.
 *
 * `returnTo` must already be a safe root-relative path; the connect route
 * checks it again.
 */
export function getSigninConnectUrl(returnTo: string): string {
  const params = new URLSearchParams({ return_to: returnTo, from: "signin" });
  return `/api/okta-one/connect?${params.toString()}`;
}
