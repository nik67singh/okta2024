import type { Page } from "@playwright/test";

export type MockUser = {
  id: string;
  name: string;
  email: string;
  image: null;
};

export const DEFAULT_E2E_USER: MockUser = {
  id: "e2e-user",
  name: "E2E User",
  email: "e2e@example.com",
  image: null,
};

// Stubs the NextAuth session and RBAC access so a page renders for a signed-in
// user. Specs that need specific permissions pass them through `access`.
export async function mockAuthenticatedUser(
  page: Page,
  options: {
    user?: MockUser;
    access?: {
      isSuperAdmin?: boolean;
      ownership?: Record<string, string[]>;
      policies?: Record<string, unknown>;
    };
  } = {},
) {
  const user = options.user ?? DEFAULT_E2E_USER;

  await page.route(/\/api\/auth\/session(?:\?.*)?$/, (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        user,
        accessToken: "e2e-access-token",
        idToken: "e2e-id-token",
        groups: [],
        expires: "2099-01-01T00:00:00.000Z",
      }),
    }),
  );

  await page.route(/\/api\/rbac\/access(?:\?.*)?$/, (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        isSuperAdmin: options.access?.isSuperAdmin ?? false,
        email: user.email,
        ownership: options.access?.ownership ?? {},
        policies: options.access?.policies ?? {},
      }),
    }),
  );
}
