import { expect, test } from "@playwright/test";

test.beforeEach(async ({ context, page }) => {
  await context.clearCookies();
  await page.route("**/api/auth/session", (route) =>
    route.fulfill({
      body: JSON.stringify({}),
      contentType: "application/json",
    }),
  );
});

test("renders the Studio sign-in experience without viewport overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/signin?returnTo=%2Fcoworker-skills");

  await expect(page.getByAltText("Okta One Studio")).toBeVisible();
  await expect(
    page.getByText("Your digital co-workers, all in one place"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Continue with Okta" }),
  ).toBeVisible();
  await expect(
    page.locator('img[src^="/images/signin/okta-one-login.svg"]'),
  ).toBeVisible();

  const dimensions = await page.evaluate(() => ({
    documentWidth: document.documentElement.scrollWidth,
    viewportWidth: window.innerWidth,
  }));
  expect(dimensions.documentWidth).toBe(dimensions.viewportWidth);
});
