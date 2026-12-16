import { expect, test, type Page } from "@playwright/test";
import { config } from "dotenv";
import { encode } from "next-auth/jwt";
import { UDP_RAG_ADMIN_GROUP } from "@/lib/rag-groups";

config({ path: ".env.local" });

test.beforeEach(async ({ context, baseURL }) => {
  test.skip(
    !baseURL || !["localhost", "127.0.0.1"].includes(new URL(baseURL).hostname),
    "Requires a local test server",
  );
  const secret = process.env.NEXTAUTH_SECRET;
  test.skip(!secret, "Set NEXTAUTH_SECRET to match the local test server");
  const name = "authjs.session-token";
  await context.addCookies([
    {
      httpOnly: true,
      name,
      sameSite: "Lax",
      url: baseURL!,
      value: await encode({
        salt: name,
        secret: secret!,
        token: {
          accessTokenExpires: Date.now() + 3_600_000,
          email: "e2e@example.com",
          name: "E2E User",
          sub: "e2e-user",
        },
      }),
    },
  ]);
});

async function mockAuthenticatedStudio(page: Page, permissions: string[] = []) {
  await page.route("**/api/auth/session", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        user: {
          id: "e2e-user",
          name: "E2E User",
          email: "e2e@example.com",
          image: null,
        },
        accessToken: "e2e-access-token",
        idToken: "e2e-id-token",
        groups: permissions,
        expires: "2099-01-01T00:00:00.000Z",
      }),
    });
  });

  await page.route("**/api/fastapi/expert-agents", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify([
        { skill_id: "compliance-ethics", name: "Compliance Ethics" },
      ]),
    });
  });

  await page.route("**/api/fastapi/tools", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify([{ id: "tool-1", name: "Policy Search" }]),
    });
  });

  await page.route("**/api/fastapi/collections", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify([{ id: "collection-1", name: "Policy Docs" }]),
    });
  });

  await page.route("**/api/fastapi/api/eval/summary", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        experiments_count: 2,
        datasets_count: 1,
        total_questions: 25,
        latest_accuracy_pct: 92,
        latest_experiment_name: "E2E smoke eval",
      }),
    });
  });

  await page.route("**/api/studio/dashboard/overview*", async (route) => {
    await route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        coworkerSkills: {
          total: 3,
          statuses: { Active: 2, Pending: 1, Draft: 0, Staging: 0, Failed: 0 },
          error: null,
        },
        dataSources: {
          total: 2,
          statuses: { Active: 1, Pending: 0, Draft: 1, Failed: 0 },
          error: null,
        },
        experiments: {
          total: 4,
          statuses: { Passed: 3, Failed: 1 },
          error: null,
        },
        tools: {
          total: 5,
          statuses: { Active: 4, Pending: 1, Draft: 0 },
          error: null,
        },
      }),
    });
  });
}

test.describe("Studio visible navigation accessibility", () => {
  test("exposes only active top-nav destinations as accessible links", async ({
    page,
  }) => {
    await mockAuthenticatedStudio(page);

    await page.goto("/");

    const nav = page.getByRole("navigation");
    await expect(nav).toBeVisible();

    await expect(
      nav.getByRole("link", { name: /^Dashboard$/ }),
    ).toHaveAttribute("href", "/");
    await expect(
      nav.getByRole("link", { name: /^Coworker Skills$/ }),
    ).toHaveAttribute("href", "/coworker-skills");
    await expect(nav.getByRole("link", { name: /^Tools$/ })).toHaveAttribute(
      "href",
      "/tools",
    );
    await expect(nav.getByRole("link", { name: /^Data$/ })).toHaveAttribute(
      "href",
      "/rag",
    );
    await expect(nav.getByRole("link", { name: /^Test$/ })).toHaveAttribute(
      "href",
      "/play",
    );

    await expect(nav.getByRole("link", { name: /^Chat$/ })).toHaveCount(0);
    await expect(
      nav.getByRole("link", { name: /Agents \(Legacy\)/ }),
    ).toHaveCount(0);
    await expect(
      nav.getByRole("link", { name: /^Unstructured Data$/ }),
    ).toHaveAttribute("href", "/udp-rag");
    await expect(nav.getByRole("link", { name: /^TEST UDP RAG$/ })).toHaveCount(
      0,
    );
  });

  test("shows Unstructured Data for all authenticated users and TEST UDP RAG only for admins", async ({
    page,
  }) => {
    await mockAuthenticatedStudio(page, [UDP_RAG_ADMIN_GROUP]);

    await page.goto("/");

    const nav = page.getByRole("navigation");

    await expect(
      nav.getByRole("link", { name: /^Unstructured Data$/ }),
    ).toHaveAttribute("href", "/udp-rag");
    await expect(
      nav.getByRole("link", { name: /^TEST UDP RAG$/ }),
    ).toHaveAttribute("href", "/test-rag");
  });

  test("keeps dashboard quick actions keyboard accessible", async ({
    page,
  }) => {
    await mockAuthenticatedStudio(page);

    await page.goto("/");

    const actions = [
      "Create coworker skill",
      "Manage data collections",
      "Create data source",
      "Test your coworker skill",
    ];

    for (const name of actions) {
      const action = page.getByRole("button", { name: new RegExp(name, "i") });
      await expect(action).toBeVisible();
      await action.focus();
      await expect(action).toBeFocused();
    }
  });

  test("shows the builder status overview", async ({ page }) => {
    await mockAuthenticatedStudio(page);
    await page.goto("/");

    const status = page
      .getByRole("heading", { name: "My status" })
      .locator("xpath=ancestor::section");
    await expect(
      status.getByRole("heading", { name: "Coworker skill" }),
    ).toBeVisible();
    await expect(
      status.getByRole("heading", { name: "Data sources" }),
    ).toBeVisible();
    await expect(
      status.getByRole("heading", { name: "Latest experiments" }),
    ).toBeVisible();
    await expect(status.getByRole("heading", { name: "Tools" })).toBeVisible();
    await expect(status.getByText("Passed")).toBeVisible();
    await expect(status.getByText("Staging")).toBeVisible();
    for (const removedWidget of [
      "Failed coworker skills & data sources",
      "Recently activated",
      "Data freshness and content failures",
    ]) {
      await expect(
        page.getByRole("heading", { name: removedWidget }),
      ).toHaveCount(0);
    }
  });

  test("opens the exact Coworker Skill status view from My status", async ({
    page,
  }) => {
    await mockAuthenticatedStudio(page);
    await page.goto("/");

    const activeSkills = page.getByRole("link", {
      name: "View active coworker skills: 2",
    });
    await expect(activeSkills).toHaveAttribute(
      "href",
      "/coworker-skills?owner=mine&dashboardStatus=active",
    );

    await activeSkills.click();
    await expect(page).toHaveURL(
      /\/coworker-skills\?owner=mine&dashboardStatus=active$/,
    );
  });

  test("links every My status card to its filtered listing", async ({
    page,
  }) => {
    await mockAuthenticatedStudio(page);
    await page.goto("/");

    await expect(
      page.getByRole("link", { name: "View all data sources" }),
    ).toHaveAttribute(
      "href",
      "/udp-rag?tab=data-sources&dataSourceOwnership=mine",
    );
    await expect(
      page.getByRole("link", { name: "View all latest experiments" }),
    ).toHaveAttribute("href", "/datasets?runBy=mine");
    await expect(
      page.getByRole("link", { name: "View all tools" }),
    ).toHaveAttribute("href", "/tools");
  });
});
