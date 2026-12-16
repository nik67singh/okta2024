import { test, expect } from "./fixtures";
import {
  datasets,
  digitalCoworkers,
  expertAgent,
  generatedAgent,
  tools,
} from "../../fixtures/studio-features";

test("Coworkers: cards render in a two-column desktop grid", async ({
  page,
  apiRequests,
}) => {
  let releaseCoworkers!: () => void;
  const coworkersResponse = new Promise<void>((resolve) => {
    releaseCoworkers = resolve;
  });
  await page.route("**/api/studio/digital-coworkers", async (route) => {
    await coworkersResponse;
    apiRequests.push("GET /api/studio/digital-coworkers");
    await route.fulfill({
      json: {
        items: digitalCoworkers.map((coworker) =>
          coworker.display_name === "Procurement"
            ? { ...coworker, status: "inactive" }
            : coworker,
        ),
        total: digitalCoworkers.length,
      },
    });
  });
  await page.goto("/digital-coworkers");
  await expect(page.getByLabel("Loading coworkers")).toBeVisible();
  await expect(page.locator(".MuiCard-root")).toHaveCount(6);
  await page.screenshot({
    fullPage: true,
    path: "/tmp/digital-coworkers-loading.png",
  });
  releaseCoworkers();
  await expect(
    page.getByRole("heading", {
      name: `Coworkers (${digitalCoworkers.length})`,
    }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "Coworkers" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByText("Dex", { exact: true })).toBeVisible();
  await expect(page.getByText("Journey", { exact: true })).toBeVisible();
  await expect(page.getByText("Amicus", { exact: true })).toBeVisible();
  await expect(page.getByText("Procurement", { exact: true })).toBeVisible();
  await expect(page.getByText("Pending", { exact: true })).toHaveCount(1);
  await expect(page.getByText("Disabled", { exact: true })).toHaveCount(1);
  await page
    .locator(".MuiCard-root")
    .filter({ hasText: "Amicus" })
    .screenshot({ path: "/tmp/digital-coworker-pending-card.png" });
  await page
    .locator(".MuiCard-root")
    .filter({ hasText: "Procurement" })
    .screenshot({ path: "/tmp/digital-coworker-disabled-card.png" });
  await expect(page.getByRole("link", { name: "5 skills" })).toHaveAttribute(
    "href",
    "/coworker-skills?category=Dex&owner=all",
  );

  const cards = page.locator(".MuiCard-root");
  await expect(cards).toHaveCount(digitalCoworkers.length);
  await expect
    .poll(async () =>
      cards.evaluateAll((elements) => {
        const first = elements[0].getBoundingClientRect();
        const second = elements[1].getBoundingClientRect();
        return Math.abs(first.top - second.top) < 2;
      }),
    )
    .toBe(true);
  const firstCard = cards.first();
  const firstLogo = firstCard.locator("img");
  const firstList = firstCard.locator("ul");
  const firstTitle = firstCard.getByText("Dex", { exact: true });
  const firstMeta = firstCard
    .getByRole("link", { name: "5 skills" })
    .locator("../..");
  const firstSubtitle = firstCard.getByText(
    "Orchestrator for digital coworkers",
    { exact: true },
  );
  await expect
    .poll(() =>
      firstCard.evaluate((element) => {
        const style = getComputedStyle(element);
        return {
          borderRadius: style.borderRadius,
          borderWidth: style.borderWidth,
        };
      }),
    )
    .toEqual({ borderRadius: "12px", borderWidth: "0px" });
  await expect
    .poll(() =>
      firstLogo.evaluate(
        (element) => getComputedStyle(element).backgroundColor,
      ),
    )
    .toBe("rgba(0, 0, 0, 0)");
  expect(
    await firstLogo.evaluate((element) => getComputedStyle(element).boxShadow),
  ).toBe("none");
  expect(
    await firstList.evaluate(
      (element) => getComputedStyle(element).listStyleType,
    ),
  ).toBe("disc");
  expect(
    await firstList.evaluate((element) => getComputedStyle(element).color),
  ).toBe("rgb(75, 75, 75)");
  expect(
    await firstList
      .locator("li")
      .first()
      .evaluate((element) => getComputedStyle(element).marginBottom),
  ).toBe("4px");
  expect(
    await firstList.evaluate((element) => {
      const style = getComputedStyle(element);
      return {
        fontFamily: style.fontFamily,
        fontSize: style.fontSize,
        fontStyle: style.fontStyle,
        fontWeight: style.fontWeight,
        letterSpacing: style.letterSpacing,
        lineHeight: style.lineHeight,
      };
    }),
  ).toEqual({
    fontFamily: "Inter",
    fontSize: "14px",
    fontStyle: "normal",
    fontWeight: "400",
    letterSpacing: "normal",
    lineHeight: "21px",
  });
  expect(
    await firstSubtitle.evaluate((element) => getComputedStyle(element).color),
  ).toBe("rgb(110, 110, 110)");
  expect(
    await firstTitle.evaluate((element) => getComputedStyle(element).color),
  ).toBe("rgb(39, 39, 39)");
  expect(
    await firstMeta.evaluate((element) => getComputedStyle(element).columnGap),
  ).toBe("16px");
  await expect
    .poll(async () => {
      const meta = await firstMeta.boundingBox();
      const list = await firstList.boundingBox();
      return meta && list
        ? Math.round(list.y - (meta.y + meta.height))
        : Number.NEGATIVE_INFINITY;
    })
    .toBeGreaterThanOrEqual(24);
  await expect
    .poll(async () => {
      const logo = await firstLogo.boundingBox();
      const title = await firstTitle.boundingBox();
      return logo && title
        ? Math.abs(logo.y - title.y)
        : Number.POSITIVE_INFINITY;
    })
    .toBeLessThan(10);
  await expect
    .poll(() =>
      page
        .locator(".MuiCard-root img")
        .evaluateAll((images) =>
          images.every(
            (image) =>
              (image as HTMLImageElement).complete &&
              (image as HTMLImageElement).naturalWidth > 0,
          ),
        ),
    )
    .toBe(true);
  await page
    .locator("#studio-main-content")
    .evaluate((element) => element.scrollTo(0, 0));
  await page.screenshot({
    fullPage: true,
    path: "/tmp/digital-coworkers-desktop.png",
  });
  await page.setViewportSize({ width: 390, height: 844 });
  const navigationToggle = page.locator(
    "#studio-side-nav-region nav button[aria-expanded='true']",
  );
  if (await navigationToggle.isVisible()) await navigationToggle.click();
  await expect
    .poll(async () =>
      cards.evaluateAll((elements) => {
        const first = elements[0].getBoundingClientRect();
        const second = elements[1].getBoundingClientRect();
        return second.top > first.bottom;
      }),
    )
    .toBe(true);
  await expect
    .poll(() =>
      firstMeta.evaluate((element) => getComputedStyle(element).flexDirection),
    )
    .toBe("column");
  await expect
    .poll(async () => {
      const subtitle = await firstSubtitle.boundingBox();
      return subtitle?.width ?? 0;
    })
    .toBeGreaterThan(80);
  await page
    .locator("#studio-main-content")
    .evaluate((element) => element.scrollTo(0, 0));
  await page.screenshot({
    fullPage: true,
    path: "/tmp/digital-coworkers-mobile.png",
  });

  expect(apiRequests).toContain("GET /api/studio/digital-coworkers");
});

test("Digital coworkers: admins can preview, add, and edit coworkers", async ({
  page,
  apiRequests,
}) => {
  const createPayloads: unknown[] = [];
  const updatePayloads: unknown[] = [];
  const createdCoworker = {
    ...digitalCoworkers[0],
    capabilities: ["Coordinates legal requests"],
    category_name: "Legal",
    display_name: "Lex",
    id: "lex-id",
    skill_count: 0,
    slug: "lex",
    subtitle: "Department: Legal",
  };
  await page.route("**/api/studio/digital-coworkers", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    createPayloads.push(route.request().postDataJSON());
    await new Promise((resolve) => setTimeout(resolve, 300));
    await route.fulfill({ json: createdCoworker, status: 201 });
  });
  await page.route(
    `**/api/studio/digital-coworkers/${digitalCoworkers[0].id}`,
    async (route) => {
      if (route.request().method() !== "PATCH") return route.fallback();
      const payload = route.request().postDataJSON();
      updatePayloads.push(payload);
      await route.fulfill({
        json: { ...digitalCoworkers[0], ...payload },
        status: 200,
      });
    },
  );

  await page.goto("/digital-coworkers");
  await page.addStyleTag({
    content: ".tsqd-parent-container { display: none !important; }",
  });
  await page.getByRole("button", { name: "Add digital coworker" }).click();
  await expect(page.getByText("Card preview")).toBeVisible();
  await page.getByLabel("Display name").fill("Lex");
  await page.getByLabel("Internal category name").fill("Legal");
  await page.getByLabel("Slug").fill("lex");
  await page.getByLabel(/Subtitle/).fill("Department: Legal");
  await page.getByLabel(/Capabilities/).fill("Coordinates legal requests");
  const drawer = page.getByLabel("Add digital coworker");
  await expect
    .poll(async () => {
      const rootFontSize = await page
        .locator("html")
        .evaluate((element) => parseFloat(getComputedStyle(element).fontSize));
      const viewportWidth =
        page.viewportSize()?.width ?? Number.POSITIVE_INFINITY;
      const expectedWidth = Math.min(44 * rootFontSize, viewportWidth);
      const actualWidth = await page
        .locator('[data-se="digital-coworker-drawer"] .MuiDrawer-paper')
        .evaluate((element) => parseFloat(getComputedStyle(element).width));
      return Math.round(actualWidth - expectedWidth);
    })
    .toBe(0);
  await page.getByText("Card preview").scrollIntoViewIfNeeded();
  await expect(page.getByText("Lex", { exact: true })).toBeVisible();
  await expect(
    page
      .getByRole("listitem")
      .filter({ hasText: "Coordinates legal requests" }),
  ).toBeVisible();
  await drawer.screenshot({ path: "/tmp/digital-coworker-add-drawer.png" });
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("status", { name: "Saving..." })).toBeVisible();
  await page.screenshot({
    fullPage: true,
    path: "/tmp/digital-coworker-saving.png",
  });
  await expect(page.getByText("Lex has been added.")).toBeVisible();
  expect(createPayloads).toEqual([
    expect.objectContaining({
      category_name: "Legal",
      display_name: "Lex",
      slug: "lex",
    }),
  ]);

  await page
    .locator(".MuiCard-root")
    .filter({ hasText: "Dex" })
    .getByRole("button")
    .click();
  await expect(page.getByText("Edit digital coworker")).toBeVisible();
  await expect(page.getByLabel("Internal category name")).toBeDisabled();
  await page.getByLabel(/Subtitle/).fill("Updated orchestrator");
  await page.screenshot({
    fullPage: true,
    path: "/tmp/digital-coworker-edit-drawer.png",
  });
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Dex has been updated.")).toBeVisible();
  expect(updatePayloads).toEqual([
    expect.objectContaining({ subtitle: "Updated orchestrator" }),
  ]);
  expect(apiRequests).toContain("GET /api/studio/digital-coworkers");
});

test("Coworker skill creation: generated prefill, validation, submission and recovery", async ({
  page,
  apiRequests,
}) => {
  await page.addInitScript(
    (prefill) =>
      sessionStorage.setItem("oap:skill-prefill", JSON.stringify(prefill)),
    generatedAgent,
  );
  const payloads: unknown[] = [];
  await page.route("**/api/studio/skills", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    const payload = route.request().postDataJSON();
    payloads.push(payload);
    await route.fulfill(
      payloads.length === 1
        ? { status: 500, json: { detail: "Synthetic save failure" } }
        : { json: { ...expertAgent, ...payload } },
    );
  });
  await page.goto("/coworker-skills/create-new");
  const navigationToggle = page.locator(
    "#studio-side-nav-region nav button[aria-expanded]",
  );
  const closeNavigation = navigationToggle;
  await expect(closeNavigation).toBeVisible();
  await expect(closeNavigation).toHaveAttribute("aria-expanded", "true");
  await expectControlToReceivePointer(closeNavigation);
  await closeNavigation.click();
  const openNavigation = navigationToggle;
  await expect(openNavigation).toBeVisible();
  await expect(openNavigation).toHaveAttribute("aria-expanded", "false");
  await expectControlToReceivePointer(openNavigation);
  await openNavigation.click();
  await expect(
    page.getByRole("textbox", { name: "Coworker skill name", exact: true }),
  ).toHaveValue(generatedAgent.skill_name);
  const coworkerSelector = page.getByRole("combobox", {
    name: /^Coworker/,
  });
  await expect(coworkerSelector).toContainText("Kota");
  await expect(
    page.locator(`input[value="${expertAgent.category_id}"]`),
  ).toHaveCount(1);
  await page.screenshot({
    fullPage: true,
    path: "/tmp/create-coworker-skill-coworker-field.png",
  });
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(
    page.getByText("Enter a system instruction before continuing.", {
      exact: true,
    }),
  ).toBeVisible();
  await page
    .getByRole("textbox", { name: "System instruction", exact: true })
    .fill("Help employees with support requests.");
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(
    page.getByRole("searchbox", { name: /Search utterances/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await page
    .getByRole("row", { name: /lookup-ticket Support server 01/ })
    .getByRole("checkbox")
    .check();
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      name: "Choose data collections (optional)",
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Next", exact: true }).click();
  await page
    .getByRole("button", { name: "Save coworker skill", exact: true })
    .click();
  await expect(page.getByText(/Synthetic save failure/)).toBeVisible();
  await page
    .getByRole("button", { name: "Save coworker skill", exact: true })
    .click();
  await expect(page.getByRole("dialog")).toBeVisible();
  expect(payloads).toHaveLength(2);
  expect(payloads[1]).toEqual(
    expect.objectContaining({
      skill_name: generatedAgent.skill_name,
      tool_ids: ["tool-1"],
      utterances: generatedAgent.sample_utterances,
    }),
  );
  expect(apiRequests).toContain("HEAD /api/studio/skills/name-exists");
});

test("Manage reviewers: immediate add and removal remain usable across viewports", async ({
  page,
  apiRequests,
}, testInfo) => {
  const reviewers = [
    {
      canRemove: false,
      displayName: "Adam Hochman",
      email: "adam.hochman@okta.com",
      grantedByEmail: "builder@example.test",
      isSelf: true,
      status: "active",
      userId: "reviewer-1",
    },
    {
      canRemove: true,
      displayName: "Justin Bell",
      email: "justin.bell@okta.com",
      grantedByEmail: "builder@example.test",
      isSelf: false,
      status: "active",
      userId: "reviewer-2",
    },
    {
      canRemove: true,
      displayName: "Emily Chen",
      email: "emily.chen@okta.com",
      grantedByEmail: "builder@example.test",
      isSelf: false,
      status: "active",
      userId: "reviewer-3",
    },
    {
      canRemove: true,
      displayName: "Michael Rivera",
      email: "michael.rivera@okta.com",
      grantedByEmail: "builder@example.test",
      isSelf: false,
      status: "active",
      userId: "reviewer-4",
    },
  ];
  const mutations: Array<{ method: string; body?: unknown; path: string }> = [];
  let failNextAdd = true;
  let failNextRemove = true;

  await page.route("**/api/studio/rbac/reviewers**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    if (method === "GET") {
      await route.fulfill({ json: reviewers });
      return;
    }
    if (method === "POST") {
      const body = request.postDataJSON() as { emails: string[] };
      mutations.push({ body, method, path });
      if (failNextAdd) {
        failNextAdd = false;
        await route.fulfill({
          json: { detail: "Reviewer could not be added. Try again." },
          status: 503,
        });
        return;
      }
      const added = body.emails.map((email, index) => ({
        displayName: "Sam Reviewer",
        email,
        granted: true,
        userCreated: false,
        userId: `reviewer-added-${index + 1}`,
      }));
      reviewers.push(
        ...added.map((entry) => ({
          canRemove: true,
          displayName: entry.displayName,
          email: entry.email,
          grantedByEmail: "builder@example.test",
          isSelf: false,
          status: "active",
          userId: entry.userId,
        })),
      );
      await route.fulfill({ json: { reviewers: added } });
      return;
    }
    await route.fallback();
  });
  await page.route("**/api/studio/rbac/reviewers/*", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const userId = path.split("/").at(-1)!;
    mutations.push({ method: request.method(), path });
    await new Promise((resolve) => setTimeout(resolve, 250));
    if (failNextRemove) {
      failNextRemove = false;
      await route.fulfill({
        json: {
          detail: "Only the person who added this reviewer can remove them.",
        },
        status: 403,
      });
      return;
    }
    const index = reviewers.findIndex((reviewer) => reviewer.userId === userId);
    if (index >= 0) reviewers.splice(index, 1);
    await route.fulfill({ status: 204 });
  });
  await page.route("**/api/studio/users/search**", (route) =>
    route.fulfill({
      json: {
        users: [{ email: "sam.reviewer@okta.com", fullName: "Sam Reviewer" }],
      },
    }),
  );

  await page.goto("/coworker-skills");
  await page.getByRole("button", { name: "Manage reviewers" }).click();
  await expect(page).toHaveURL(/\/coworker-skills\/reviewers\/mine$/);
  await expect(
    page.getByRole("heading", { name: "Manage reviewers(4)" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Select all" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Select none" })).toHaveCount(
    0,
  );
  const routeRequests: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (
      url.pathname.startsWith("/coworker-skills/reviewers/") &&
      url.searchParams.has("_rsc")
    ) {
      routeRequests.push(request.url());
    }
  });
  await page.getByRole("tab", { name: "Other reviewers" }).click();
  await expect(page).toHaveURL(/\/coworker-skills\/reviewers\/all$/);
  await expect(page.getByLabel(/Loading/)).toHaveCount(0);
  expect(routeRequests).toEqual([]);
  await testInfo.attach("manage-reviewers-other-tab", {
    body: await page.screenshot(),
    contentType: "image/png",
  });
  await page.getByRole("tab", { name: "My reviewers" }).click();
  await expect(page).toHaveURL(/\/coworker-skills\/reviewers\/mine$/);
  expect(routeRequests).toEqual([]);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Add reviewer(s)" });
  await expect(dialog).toBeVisible();

  const search = dialog.getByRole("combobox", { name: /Search by email/ });
  await search.fill("sam");
  await page
    .getByRole("option", { name: "Sam Reviewer (sam.reviewer@okta.com)" })
    .click();
  await dialog.getByRole("button", { name: "Add", exact: true }).click();
  await expect(
    dialog.getByText("Reviewer could not be added. Try again."),
  ).toBeVisible();
  await testInfo.attach("manage-reviewers-add-error", {
    body: await page.screenshot(),
    contentType: "image/png",
  });
  await page.screenshot({ path: "/tmp/manage-reviewers-add-error.png" });
  await dialog.getByRole("button", { name: "Add", exact: true }).click();
  await expect(
    page.getByText("Sam Reviewer (sam.reviewer@okta.com) has been added."),
  ).toBeVisible();
  const feedbackBox = await page
    .getByRole("status")
    .filter({ hasText: "has been added" })
    .boundingBox();
  const tabsBox = await page.getByRole("tablist").boundingBox();
  expect(feedbackBox).not.toBeNull();
  expect(tabsBox).not.toBeNull();
  expect(
    tabsBox!.y - (feedbackBox!.y + feedbackBox!.height),
  ).toBeLessThanOrEqual(12);
  await expect(page.getByText("Sam Reviewer", { exact: true })).toBeVisible();
  expect(mutations[0]).toEqual({
    body: { emails: ["sam.reviewer@okta.com"] },
    method: "POST",
    path: "/api/studio/rbac/reviewers",
  });

  await testInfo.attach("manage-reviewers-desktop", {
    body: await page.screenshot(),
    contentType: "image/png",
  });
  await page.screenshot({ path: "/tmp/manage-reviewers-desktop.png" });
  await page.setViewportSize({ height: 844, width: 390 });
  await expect(
    page.getByRole("heading", { name: /Manage reviewers/ }),
  ).toBeVisible();
  await testInfo.attach("manage-reviewers-mobile", {
    body: await page.screenshot(),
    contentType: "image/png",
  });
  await page.screenshot({ path: "/tmp/manage-reviewers-mobile.png" });

  await page.setViewportSize({ height: 720, width: 1280 });
  const samRow = page.getByRole("row", { name: /Sam Reviewer/ });
  await samRow.getByRole("checkbox").click();
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByLabel("Removing reviewers...")).toBeVisible();
  await expect(
    page.getByText("Only the person who added this reviewer can remove them."),
  ).toBeVisible();
  await expect(page.getByText("Sam Reviewer", { exact: true })).toBeVisible();
  await testInfo.attach("manage-reviewers-remove-error", {
    body: await page.screenshot(),
    contentType: "image/png",
  });
  await page.screenshot({ path: "/tmp/manage-reviewers-remove-error.png" });
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await expect(page.getByText("Sam Reviewer", { exact: true })).toHaveCount(0);
  await expect(
    page.getByText("Sam Reviewer (sam.reviewer@okta.com) has been removed."),
  ).toBeVisible();
  await testInfo.attach("manage-reviewers-remove-success", {
    body: await page.screenshot(),
    contentType: "image/png",
  });
  await page.screenshot({ path: "/tmp/manage-reviewers-remove-success.png" });
  expect(mutations.at(-1)).toEqual({
    method: "DELETE",
    path: "/api/studio/rbac/reviewers/reviewer-added-1",
  });
  expect(apiRequests).toContain("GET /api/studio/skills");
});

test("Generate coworker skills: stored categories render as coworker names", async ({
  page,
  apiRequests,
}) => {
  await page.route("**/api/fastapi/expert-agents/generate", async (route) => {
    await route.fulfill({
      json: {
        skills: [
          {
            ...generatedAgent,
            tools_needed: [],
            guardrails: [],
            escalation_triggers: [],
            status: "new",
          },
        ],
        tools: [],
      },
    });
  });
  await page.route("**/api/fastapi/expert-agents/compare", async (route) => {
    await route.fulfill({ json: { results: [] } });
  });

  await page.goto("/coworker-skills/generate");
  await expect(
    page.getByRole("heading", { name: "Generate Coworker Skills" }),
  ).toBeVisible();
  await page
    .getByLabel("Option B — Describe Requirements as Text")
    .fill("Create an employee support skill.");
  await page
    .getByRole("button", { name: "Generate coworker skills →" })
    .click();

  await expect(page.getByText("Kota", { exact: true })).toBeVisible();
  await expect(
    page.getByText("Add a coworker skill", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Support", { exact: true })).toHaveCount(0);
  await expect(
    page.getByText("Add an expert agent", { exact: true }),
  ).toHaveCount(0);
  await page.screenshot({
    fullPage: true,
    path: "/tmp/generate-coworker-skills-coworker-name.png",
  });
  expect(apiRequests).toContain("GET /api/studio/skills/categories");
});

async function expectControlToReceivePointer(
  control: import("@playwright/test").Locator,
) {
  await expect
    .poll(() =>
      control.evaluate((element) => {
        const rect = element.getBoundingClientRect();
        const hit = document.elementFromPoint(
          rect.left + rect.width / 2,
          rect.top + rect.height / 2,
        );
        return hit === element || element.contains(hit);
      }),
    )
    .toBe(true);
}

test("Dataset questions: download and experiment navigation", async ({
  page,
  apiRequests,
}) => {
  await page.goto(`/datasets/${datasets[0].id}/questions`);
  await expect(page.getByText(questionsText)).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download questions" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.csv$/);
  await page
    .getByRole("button", { name: "New experiment", exact: true })
    .click();
  await expect(page).toHaveURL(
    new RegExp(`/datasets/experiments/new\\?datasetId=${datasets[0].id}`),
  );
  expect(apiRequests).toContain(
    `GET /api/studio/eval/datasets/${datasets[0].id}/questions`,
  );
});

test("Dataset questions: failed request recovers through Retry", async ({
  page,
  apiRequests,
}) => {
  await page.route("**/api/studio/eval/datasets/*/questions?*", (route) =>
    route.fulfill({ status: 500, json: { detail: "Synthetic failure" } }),
  );
  await page.goto(`/datasets/${datasets[0].id}/questions`);
  await expect(
    page.getByRole("button", { name: "Retry", exact: true }),
  ).toBeVisible();
  await page.unroute("**/api/studio/eval/datasets/*/questions?*");
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.getByText(questionsText)).toBeVisible();
  expect(apiRequests).toContain(
    `GET /api/studio/eval/datasets/${datasets[0].id}/questions`,
  );
});

test("Datasets: pagination and search preserve usable actions", async ({
  page,
  apiRequests,
}) => {
  await page.goto("/datasets");
  await expect(
    page.getByRole("link", { name: datasets[0].name!, exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(
    page.getByRole("link", { name: datasets[10].name!, exact: true }),
  ).toBeVisible();
  await page.getByRole("searchbox").fill(datasets[0].name!);
  await expect(
    page.getByRole("link", { name: datasets[0].name!, exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: datasets[10].name!, exact: true }),
  ).toBeHidden();
  expect(apiRequests).toContain("GET /api/studio/eval/datasets");
});

test("Dataset permissions: restricted viewers cannot start a run", async ({
  page,
  apiRequests,
}) => {
  await page.route("**/api/rbac/access", (route) =>
    route.fulfill({
      json: {
        isSuperAdmin: false,
        email: "viewer@example.test",
        ownership: {},
      },
    }),
  );
  await page.goto(`/datasets/${datasets[0].id}/questions`);
  await expect(page.getByText(questionsText)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "New experiment", exact: true }),
  ).toBeDisabled();
  expect(apiRequests).not.toContain("POST /api/studio/eval/run-routing");
});

for (const viewport of [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
  { width: 1280, height: 500 },
]) {
  test(`Feature visual inventory ${viewport.width}x${viewport.height}`, async ({
    page,
    apiRequests,
  }, testInfo) => {
    await page.setViewportSize(viewport);
    await page.emulateMedia({ reducedMotion: "reduce" });
    for (const [path, linkName] of [
      ["/datasets", datasets[0].name!],
      ["/coworker-skills", expertAgent.skill_name],
      ["/tools", tools[0].mcpServerName!],
    ]) {
      await page.goto(path);
      await expect(
        page.getByRole("link", { name: linkName, exact: true }),
      ).toBeVisible();
      await testInfo.attach(path.slice(1), {
        body: await page.screenshot({
          fullPage: true,
          path: testInfo.outputPath(`${path.slice(1)}.png`),
        }),
        contentType: "image/png",
      });
    }
    expect(apiRequests.length).toBeGreaterThan(0);
  });
}

test("Tools: search, drawer health, keyboard dismissal and registration notice", async ({
  page,
  apiRequests,
}) => {
  await page.goto("/tools");
  const trigger = page.getByRole("link", {
    name: tools[0].mcpServerName!,
    exact: true,
  });
  await trigger.click();
  await expect(
    page.getByRole("heading", { name: tools[0].mcpServerName! }),
  ).toBeVisible();
  await expect(page.getByText(/^healthy$/i)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await page
    .getByRole("searchbox", { name: /Search MCP servers/ })
    .fill(tools[1].mcpServerName!);
  await expect(trigger).toBeHidden();
  await page.getByRole("button", { name: "Register tool" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  expect(apiRequests).toContain("GET /api/studio/tools/healthcheck");
});

test("Datasets: embedded expansion makes no experiment or result requests", async ({
  page,
  apiRequests,
}) => {
  await page.goto("/datasets");
  const row = page.getByRole("row", { name: new RegExp(datasets[0].name!) });
  await row.getByRole("button", { name: /expand/i }).click();
  await expect(
    page.getByRole("link", { name: datasets[0].experiments![0].name! }),
  ).toBeVisible();
  expect(
    apiRequests.filter((path) =>
      /\/experiments|\/results|\/status\//.test(path),
    ),
  ).toEqual([]);
  await page
    .getByRole("link", { name: datasets[0].name!, exact: true })
    .click();
  await expect(page).toHaveURL(
    new RegExp(`/datasets/${datasets[0].id}/experiments`),
  );
  await page.getByRole("tab", { name: /Questions/ }).click();
  await expect(page).toHaveURL(
    new RegExp(`/datasets/${datasets[0].id}/questions`),
  );
  await expect(page.getByText(questionsText)).toBeVisible();
});
const questionsText = "How do I resolve support request 1?";

test("Coworker skills: real route drawer, history and focus restoration", async ({
  page,
  apiRequests,
}) => {
  await page.goto("/coworker-skills");
  await expect(
    page.getByRole("columnheader", { name: /^Coworker Sort/ }),
  ).toBeVisible();
  await expect(page.getByText("Kota", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Support", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Filters", exact: true }).click();
  await expect(page.getByRole("menuitem", { name: /^Coworker/ })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.screenshot({
    fullPage: true,
    path: "/tmp/coworker-skills-coworker-branding.png",
  });
  const trigger = page.getByRole("link", {
    name: expertAgent.skill_name,
    exact: true,
  });
  await trigger.click();
  await expect(page).toHaveURL(
    new RegExp(`/coworker-skills/${expertAgent.skill_id}`),
  );
  const detailsDialog = page.getByRole("dialog");
  await expect(detailsDialog).toBeVisible();
  await expect(
    detailsDialog.getByText("Coworker", { exact: true }),
  ).toBeVisible();
  await expect(detailsDialog.getByText("Kota", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/\/coworker-skills\?owner=mine$/);
  await expect(trigger).toBeFocused();
  expect(apiRequests).toContain(
    `GET /api/studio/skills/${expertAgent.skill_id}`,
  );
});
