import NextAuth from "next-auth";
import type { NextAuthConfig } from "next-auth";
import Okta from "next-auth/providers/okta";
import { pickProfileAttributes } from "@/lib/okta-profile-attributes";

async function refreshOktaAccessToken(token: any) {
  if (Date.now() < (token.accessTokenExpires as number) - 5 * 60 * 1000) {
    return token;
  }

  if (!token.refreshToken) {
    console.error("No refresh token available — user must re-authenticate");
    return { ...token, error: "RefreshAccessTokenError" };
  }

  try {
    // Build the token endpoint from the SAME issuer the provider logs in
    // against (OKTA_ISSUER). A refresh_token can only be redeemed at the
    // authorization server that issued it. Targeting a different server makes
    // Okta reject the grant with "The grant was issued for another authorization
    // server", silently signing users out on refresh.
    //
    // OKTA_ISSUER may be org-level (https://domain) or auth-server-level
    // (https://domain/oauth2/default). Detect /oauth2/ so we never
    // double-append it, and strip trailing slashes before appending.
    const rawIssuer = (process.env.OKTA_ISSUER ?? "").replace(/\/$/, "");
    const tokenEndpoint = rawIssuer.includes("/oauth2/")
      ? `${rawIssuer}/v1/token`
      : `${rawIssuer}/oauth2/v1/token`;
    const response = await fetch(tokenEndpoint, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        grant_type: "refresh_token",
        client_id: process.env.OKTA_CLIENT_ID!,
        client_secret: process.env.OKTA_CLIENT_SECRET!,
        refresh_token: token.refreshToken as string,
      }),
    });

    const text = await response.text();
    if (!text) {
      throw new Error(
        `Empty response from Okta token endpoint (status ${response.status})`,
      );
    }

    const refreshed = JSON.parse(text);

    if (!response.ok) throw refreshed;

    return {
      ...token,
      accessToken: refreshed.access_token,
      idToken: refreshed.id_token ?? token.idToken,
      accessTokenExpires: Date.now() + refreshed.expires_in * 1000,
      refreshToken: refreshed.refresh_token ?? token.refreshToken,
    };
  } catch (error) {
    console.error("Failed to refresh Okta access token:", error);
    return { ...token, error: "RefreshAccessTokenError" };
  }
}

// How long to wait for the provisioning call before giving up on it. Short on purpose:
// this runs inside the sign-in path, and a slow API must not hold a user at the redirect.
const STUDIO_SYNC_TIMEOUT_MS = 5000;

function getFastApiBaseUrl(): string {
  const fastApiUrl =
    typeof globalThis !== "undefined" &&
    (globalThis as any).process?.env?.FASTAPI_BASE_URL;
  return fastApiUrl || "http://localhost:8000";
}

/**
 * Create the signed-in user's `studio_user` row (RBAC design §4.3).
 *
 * Every studio_role_assignment row is a NOT NULL foreign key into studio_user, so a person
 * cannot be granted or own anything until this has run for them once. The endpoint takes no
 * body — identity comes from the verified token — and is idempotent, so calling it on every
 * sign-in is free.
 *
 * We send the ID token, not the access token: its audience is the client_id that the API
 * validates against, and it is the token that carries the `email` claim provisioning needs.
 * Same credential the /api/fastapi/rag proxy forwards.
 *
 * NEVER throws and is never awaited. A provisioning outage must not be able to block or
 * delay sign-in — an unprovisioned user is recoverable on their next login, a user who
 * cannot log in at all is not.
 */
async function syncStudioUser(idToken: string): Promise<void> {
  try {
    const response = await fetch(`${getFastApiBaseUrl()}/api/users/sync`, {
      method: "POST",
      headers: { Authorization: `Bearer ${idToken}` },
      signal: AbortSignal.timeout(STUDIO_SYNC_TIMEOUT_MS),
    });
    if (!response.ok) {
      const body = await response.text().catch(() => "");
      console.error(
        `Studio user sync failed (${response.status}): ${body.slice(0, 300)}`,
      );
    }
  } catch (error) {
    // Includes the timeout abort. Logged, never rethrown.
    console.error("Studio user sync failed:", error);
  }
}

export const authConfig: NextAuthConfig = {
  secret: process.env.NEXTAUTH_SECRET,
  providers: [
    Okta({
      clientId: process.env.OKTA_CLIENT_ID,
      clientSecret: process.env.OKTA_CLIENT_SECRET,
      issuer: process.env.OKTA_ISSUER,
      authorization: {
        params: {
          scope: "openid profile email offline_access groups",
        },
      },
    }),
  ],
  pages: {
    signIn: "/signin",
  },
  session: {
    strategy: "jwt",
    maxAge: 24 * 60 * 60, // 24 hours
  },
  callbacks: {
    async jwt({ token, account, profile }) {
      if (account) {
        token.accessToken = account.access_token;
        token.idToken = account.id_token;
        token.refreshToken = account.refresh_token;
        token.accessTokenExpires = account.expires_at
          ? account.expires_at * 1000
          : Date.now() + 3600 * 1000;
        // groups is on the ID token (profile) when the IDENTITY claim is configured,
        // and on the access token when only the RESOURCE claim is configured.
        // Decode access token as fallback so groups always populate regardless.
        let atPayload: Record<string, unknown> | undefined;
        if (account.access_token) {
          try {
            atPayload = JSON.parse(
              Buffer.from(
                account.access_token.split(".")[1],
                "base64url",
              ).toString(),
            );
          } catch {
            /* ignore decode errors */
          }
        }
        let groups: string[] = (profile as { groups?: string[] })?.groups ?? [];
        if (!groups.length) {
          groups = (atPayload?.groups as string[] | undefined) ?? [];
        }
        token.groups = groups;
        // Same ID-token-then-access-token lookup as groups. Captured once at sign-in: a
        // change in Okta shows up on the user's next login.
        token.profileAttributes = pickProfileAttributes(
          profile as Record<string, unknown> | undefined,
          atPayload,
        );
        token.email =
          (profile as { email?: string; preferred_username?: string })?.email ??
          (profile as { email?: string; preferred_username?: string })
            ?.preferred_username ??
          token.email;

        // Provision the studio_user row for RBAC. This branch runs ONLY on initial
        // sign-in (`account` is undefined on subsequent token refreshes), which is the
        // right cadence — but it also means a failure here leaves the user unprovisioned
        // until their next sign-in, so failures are logged rather than swallowed silently.
        if (account.id_token) {
          void syncStudioUser(account.id_token);
        } else {
          console.error(
            "No Okta ID token on sign-in — skipping Studio user sync. Check that the " +
              "`openid` scope is requested and the provider returns an id_token.",
          );
        }

        return token;
      }

      return refreshOktaAccessToken(token);
    },
    async session({ session, token }) {
      if (session.user) {
        session.user.id = token.sub ?? "";
        session.user.email = token.email ?? session.user.email ?? "";
        session.accessToken = token.accessToken ?? "";
        session.idToken = token.idToken ?? "";
        session.groups = token.groups ?? [];
        session.profileAttributes = token.profileAttributes ?? {};
        session.error = token.error;
      }
      return session;
    },
  },
};

export const {
  handlers,
  auth,
  signIn: serverSignIn,
  signOut: serverSignOut,
} = NextAuth(authConfig);
