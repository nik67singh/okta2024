import { expect, test, type BrowserContext, type Page } from "@playwright/test";
import { config } from "dotenv";
import { encode } from "next-auth/jwt";
import type { SkillResponse } from "@/lib/apiClient";

config({ path: ".env.local" });

const agents: SkillResponse[] = Array.from({ length: 25 }, (_, index) => ({
  skill_id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, "0")}`,
  skill_name: `Support agent ${String(index + 1).padStart(2, "0")}`,
  skill_description: "Help employees with support requests",
  status: "draft",
  category_name: "Support",
  created_at: "2026-09-17T00:00:00Z",
  updated_at: "2026-09-17T00:00:00Z",
  tools: [],
  utterances: [],
}));
const directAgent = {
  ...agents[0],
  skill_id: "fa977045-4f07-4a18-8b63-264ff9f09f0b",
  skill_name: "Direct agent",
};
const urlFor = (agent: SkillResponse) => `/coworker-skills/${agent.skill_id}`;

// Authenticate only against a local test server. All API traffic is intercepted.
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
      name,
      value: await encode({
        secret: secret!,
        salt: name,
        token: {
          sub: "drawer-e2e",
          email: "drawer-e2e@example.com",
          name: "Drawer Tester",
          accessTokenExpires: Date.now() + 3600_000,
        },
      }),
      url: baseURL!,
      httpOnly: true,
      sameSite: "Lax",
    },
  ]);
});

async function mockApi(context: BrowserContext) {
  const state = {
    listAgents: agents,
    details: [] as string[],
    unexpected: [] as string[],
    status: 200,
    delay: 0,
    detailsWait: Promise.resolve(),
    canEdit: true,
    isSuperAdmin: false,
    ownedSkillIds: [...agents, directAgent].map((agent) => agent.skill_id),
    agentStatus: "draft" as SkillResponse["status"],
    utterances: [] as NonNullable<SkillResponse["utterances"]>,
    metadata: {} as Partial<SkillResponse>,
    collectionRequests: [] as string[],
    collectionStatus: 200,
    collectionWait: Promise.resolve(),
    sourceIds: ["source-1", "source-1", "source-2"],
  };
  await context.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    let body: unknown;
    if (path === "/api/auth/session") {
      body = {
        user: {
          id: "drawer-e2e",
          name: "Drawer Tester",
          email: "drawer-e2e@example.com",
        },
        expires: "2099-01-01T00:00:00Z",
      };
    } else if (path === "/api/rbac/access") {
      body = {
        isSuperAdmin: state.isSuperAdmin,
        email: "drawer-e2e@example.com",
        ownership: {
          skill: state.canEdit ? state.ownedSkillIds : [],
        },
      };
    } else if (
      ["/api/fastapi/collections", "/api/fastapi/tools"].includes(path)
    )
      body = [];
    else if (
      path === "/api/studio/collections" ||
      path.startsWith("/api/studio/rag/collections/")
    ) {
      state.collectionRequests.push(path);
      await state.collectionWait;
      await route.fulfill({
        status: state.collectionStatus,
        json:
          state.collectionStatus !== 200
            ? { detail: "Unavailable" }
            : path === "/api/studio/collections"
              ? [
                  {
                    id: "collection-1",
                    name: "Support knowledge",
                    details: state.sourceIds.map((id) => ({ id })),
                  },
                ]
              : {
                  id: "collection-1",
                  name: "Support knowledge",
                  data_source_ids: state.sourceIds,
                },
      });
      return;
    } else if (/^\/api\/studio\/skills\/[^/]+\/prompt$/.test(path))
      body = { prompt: "Support instructions" };
    else if (path === "/api/studio/skills") body = state.listAgents;
    else if (path === "/api/studio/skills/categories") body = [];
    else if (/^\/api\/studio\/skills\/[^/]+$/.test(path)) {
      state.details.push(path);
      await state.detailsWait;
      if (state.delay)
        await new Promise((resolve) => setTimeout(resolve, state.delay));
      const agent = [...agents, directAgent].find((item) =>
        path.endsWith(item.skill_id),
      );
      await route.fulfill({
        status: state.status === 200 && !agent ? 404 : state.status,
        json:
          state.status === 200 && agent
            ? {
                ...agent,
                status: state.agentStatus,
                utterances: state.utterances,
                ...state.metadata,
              }
            : { detail: "Unavailable" },
      });
      return;
    } else {
      state.unexpected.push(`${route.request().method()} ${path}`);
      await route.fulfill({
        status: 501,
        json: { detail: "Unmocked request" },
      });
      return;
    }
    await route.fulfill({ json: body });
  });
  return state;
}

const drawer = (page: Page) =>
  page
    .locator(".MuiDrawer-paper")
    .filter({ has: page.getByRole("button", { name: "Close details" }) });

for (const width of [1440, 390]) {
  test(`draft next steps banner has keyboard-accessible destinations at ${width}px`, async ({
    page,
    context,
  }) => {
    await mockApi(context);
    await page.setViewportSize({ width, height: 900 });
    await page.goto(urlFor(directAgent));
    const panel = drawer(page);
    const collisionLink = panel.getByRole("link", {
      name: "Test and fix all high-similarity collisions",
    });
    const evalLink = panel.getByRole("link", {
      name: "Evaluate the coworker skill",
    });
    await expect(collisionLink).toBeVisible();
    await expect(collisionLink).toHaveAttribute(
      "href",
      `${urlFor(directAgent)}/edit?step=set-utterances`,
    );
    await collisionLink.focus();
    await page.keyboard.press("Tab");
    await expect(evalLink).toBeFocused();
    await expect(evalLink).toHaveAttribute("href", "/datasets");
    await page.screenshot({ path: `/tmp/draft-next-steps-${width}.png` });
    await evalLink.press("Enter");
    await expect(page).toHaveURL("/datasets");
  });
}

test("clone announces pending progress and keeps confirmation open after failure", async ({
  page,
  context,
}) => {
  const state = await mockApi(context);
  state.agentStatus = "active";
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  let requests = 0;
  await context.route("**/api/studio/skills/*/clone", async (route) => {
    requests += 1;
    await pending;
    await route.fulfill({ status: 500, json: { detail: "Clone failed" } });
  });
  await page.goto(urlFor(directAgent));
  await drawer(page)
    .getByRole("button", { name: "Clone coworker skill", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Clone the coworker skill" });
  await dialog.getByRole("button", { name: "Clone", exact: true }).click();
  try {
    await expect(
      dialog.getByRole("button", { name: /Cloning/ }),
    ).toBeDisabled();
    await expect(dialog.getByRole("status")).toContainText("Cloning");
    await expect(dialog.getByRole("button", { name: "Cancel" })).toBeDisabled();
  } finally {
    release();
  }
  await expect(dialog.getByRole("alert")).toContainText(
    "Failed to clone coworker skill",
  );
  await expect(
    dialog.getByRole("button", { name: "Clone", exact: true }),
  ).toBeEnabled();
  expect(requests).toBe(1);
});

for (const width of [1440, 390]) {
  test(`clone confirmation supports keyboard cancellation at ${width}px`, async ({
    page,
    context,
  }) => {
    const state = await mockApi(context);
    state.agentStatus = "active";
    let cloneRequests = 0;
    page.on("request", (request) => {
      if (request.method() === "POST" && request.url().endsWith("/clone"))
        cloneRequests += 1;
    });
    await page.setViewportSize({ width, height: 900 });
    await page.goto(urlFor(directAgent));
    const clone = drawer(page).getByRole("button", {
      name: "Clone coworker skill",
      exact: true,
    });
    await expect(clone).toBeEnabled();
    await clone.focus();
    await clone.press("Enter");
    const dialog = page.getByRole("dialog", {
      name: "Clone the coworker skill",
    });
    await expect(dialog).toBeVisible();
    await expect(dialog).toContainText(
      "A clone of the coworker skill will be created.",
    );
    const bounds = await dialog.boundingBox();
    expect(bounds!.x).toBeGreaterThanOrEqual(0);
    expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width);
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(page).toHaveURL(urlFor(directAgent));
    await expect(clone).toBeFocused();
    await clone.press("Enter");
    await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(dialog).toBeHidden();
    await expect(clone).toBeFocused();
    expect(cloneRequests).toBe(0);
  });
}

test("cancelling clone from the draft drawer menu preserves the drawer", async ({
  page,
  context,
}) => {
  await mockApi(context);
  await page.goto(urlFor(directAgent));
  const more = drawer(page).getByRole("button", { name: "More", exact: true });
  await more.click();
  await page
    .getByRole("menuitem", { name: "Clone coworker skill", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Clone the coworker skill" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(page).toHaveURL(urlFor(directAgent));
  await expect(more).toBeFocused();
});

for (const [heading, sortLabel] of [
  ["Coworker skill name", "coworker skill name"],
  ["Status", "status"],
  ["Description", "description"],
  ["Category", "category"],
  ["Owner", "owner"],
  ["Last edit time", "last edit time"],
]) {
  test(`coworker skill sort tooltips use sentence case for ${heading}`, async ({
    page,
    context,
  }) => {
    const state = await mockApi(context);
    state.listAgents = ["Zeta", "Alpha"].map((prefix, index) => ({
      ...agents[index],
      skill_name: `${prefix} agent`,
      skill_description: `${prefix} description`,
      category_name: `${prefix} category`,
      owners: [
        {
          user_id: prefix,
          display_name: `${prefix} Owner`,
          email: `${prefix.toLowerCase()}@okta.com`,
          status: "active",
        },
      ],
      status: prefix === "Alpha" ? "approved" : "draft",
      updated_at:
        prefix === "Alpha" ? "2026-01-01T00:00:00Z" : "2026-02-01T00:00:00Z",
    }));
    await page.setViewportSize({ width: 1600, height: 1000 });
    await page.goto("/coworker-skills");
    const column = page
      .getByRole("columnheader")
      .filter({ has: page.getByText(heading, { exact: true }) });
    await expect(column.getByText(heading, { exact: true })).toBeVisible();
    const control = column.getByRole("button", {
      name: new RegExp(
        `^(Sort by|Sorted by) ${sortLabel} (ascending|descending)$`,
      ),
    });
    await control.hover();
    await expect(page.getByRole("tooltip")).toHaveText(
      new RegExp(`^Sort by ${sortLabel} (ascending|descending)$`),
    );
    const initialLabel = await control.getAttribute("aria-label");
    const firstDirection = initialLabel!.endsWith("descending")
      ? "descending"
      : "ascending";
    const secondDirection =
      firstDirection === "ascending" ? "descending" : "ascending";
    const agentLinks = page.getByRole("link", { name: /^(Alpha|Zeta) agent$/ });
    await expect(agentLinks).toHaveText(["Zeta agent", "Alpha agent"]);
    await control.focus();
    for (const direction of [firstDirection, secondDirection]) {
      await control.press("Enter");
      await expect(control).toHaveAccessibleName(
        `Sorted by ${sortLabel} ${direction}`,
      );
      await expect(column).toHaveAttribute("aria-sort", direction);
      await control.hover();
      await expect(page.getByRole("tooltip")).toHaveText(
        `Sorted by ${sortLabel} ${direction}`,
      );
      await expect(agentLinks).toHaveText(
        direction === "ascending"
          ? ["Alpha agent", "Zeta agent"]
          : ["Zeta agent", "Alpha agent"],
      );
      await expect(column.getByText(heading, { exact: true })).toBeVisible();
    }
    expect(state.unexpected).toEqual([]);
  });
}

for (const width of [1440, 390]) {
  test(`owner tooltip is anchored to the summary on hover and focus at ${width}px`, async ({
    page,
    context,
  }, testInfo) => {
    const state = await mockApi(context);
    state.metadata = {
      owners: [
        "Aneesh Dua",
        "Deepankar Chanda",
        "Hrishikesh Kumar",
        "Uthaiah BB",
      ].map((name, index) => ({
        user_id: String(index),
        display_name: name,
        email: `owner${index}@okta.com`,
        status: "active",
      })),
    };
    await page.setViewportSize({ width, height: 900 });
    await page.goto(urlFor(directAgent));
    const owner = drawer(page).getByText("Aneesh Dua", { exact: true });
    const summary = owner.locator("..");
    const trigger = owner.locator("xpath=ancestor::*[@tabindex='0'][1]");
    await trigger.hover();
    const tooltip = page.getByRole("tooltip");
    await expect(tooltip).toContainText(
      "Aneesh Dua, Deepankar Chanda, Hrishikesh Kumar, Uthaiah BB",
    );
    await expect(tooltip).toHaveAttribute("data-popper-placement", "bottom");
    const anchorBounds = (await trigger.boundingBox())!;
    const summaryBounds = (await summary.boundingBox())!;
    expect(
      Math.abs(anchorBounds.width - summaryBounds.width),
    ).toBeLessThanOrEqual(1);
    const tooltipBounds = (await tooltip.boundingBox())!;
    expect(tooltipBounds.y).toBeGreaterThanOrEqual(
      anchorBounds.y + anchorBounds.height - 1,
    );
    expect(tooltipBounds.x).toBeLessThan(anchorBounds.x + anchorBounds.width);
    expect(tooltipBounds.x + tooltipBounds.width).toBeGreaterThan(
      anchorBounds.x,
    );
    await page.screenshot({
      path: testInfo.outputPath(`owner-tooltip-${width}.png`),
      animations: "disabled",
    });
    await drawer(page)
      .getByRole("heading", { name: directAgent.skill_name })
      .hover();
    await expect(tooltip).toBeHidden();
    await trigger.focus();
    await expect(tooltip).toBeVisible();
    await drawer(page)
      .getByRole("button", { name: "More", exact: true })
      .focus();
    await expect(tooltip).toBeHidden();
    await expect(drawer(page)).toBeVisible();
    expect(state.unexpected).toEqual([]);
  });
}

for (const width of [1440, 390]) {
  for (const source of ["Kendra", "UDP"]) {
    test(`drawer metadata shows real counts and accessible long content for ${source} at ${width}px`, async ({
      page,
      context,
    }, testInfo) => {
      const state = await mockApi(context);
      state.metadata = {
        skill_description:
          "Help employees resolve support requests and use the knowledge base to find accurate information. ".repeat(
            10,
          ),
        collection_id: "collection-1",
        collection_source: source,
        tools: [{ tool_id: "a" }, { tool_id: "a" }, { tool_id: "b" }],
        last_updated_by: "editor@okta.com",
        owners: [
          {
            user_id: "one",
            display_name: "Primary owner with a very long display name ".repeat(
              5,
            ),
            email: "primary@okta.com",
            status: "active",
          },
          {
            user_id: "two",
            display_name: "Second Owner",
            email: "second@okta.com",
            status: "active",
          },
          {
            user_id: "three",
            display_name: "Third Owner",
            email: "third@okta.com",
            status: "active",
          },
        ],
      };
      await page.setViewportSize({ width, height: 900 });
      await page.goto(urlFor(directAgent));
      const panel = drawer(page);
      await expect(panel.getByText("Support knowledge")).toBeVisible();
      // StrictMode cancels and restarts signal-aware queries on initial mount.
      expect([...new Set(state.collectionRequests)]).toEqual([
        source === "UDP"
          ? "/api/studio/rag/collections/collection-1"
          : "/api/studio/collections",
      ]);
      const more = panel.getByRole("button", {
        name: "View more",
        exact: true,
      });
      await expect(more).toHaveAttribute("aria-expanded", "false");
      await expect(more).toHaveCSS("border-top-width", "0px");
      await expect(more).toHaveCSS("padding", "0px");
      await expect(more).toHaveCSS("text-decoration-line", "underline");
      await more.focus();
      await page.keyboard.press("Enter");
      const less = panel.getByRole("button", {
        name: "Show less",
        exact: true,
      });
      await expect(less).toHaveAttribute("aria-expanded", "true");
      await expect(less).toBeFocused();
      await less.press("Space");
      await expect(more).toHaveAttribute("aria-expanded", "false");
      await expect(page).toHaveURL(`${urlFor(directAgent)}?owner=mine`);
      const tools = panel.getByRole("link", { name: /Tools: 2/ });
      const sources = panel.getByRole("link", { name: /Data sources: 2/ });
      await expect(tools).toHaveAttribute("href", "/tools");
      await expect(sources).toHaveAttribute(
        "href",
        source === "UDP" ? "/udp-rag" : "/rag",
      );
      for (const link of [tools, sources])
        await expect(link).toHaveAttribute("target", "_blank");
      await expect(panel.getByText("+2", { exact: true })).toBeVisible();
      const owner = panel.getByText(state.metadata.owners![0].display_name!, {
        exact: true,
      });
      await owner.locator("xpath=ancestor::*[@tabindex='0'][1]").focus();
      await expect(page.getByRole("tooltip")).toContainText(
        "Second Owner, Third Owner",
      );
      await more.focus();
      await expect(panel.getByText(/by editor@okta.com/)).toBeVisible();
      const grid = panel.locator("dl").first();
      await expect(grid.locator("dt")).toHaveText([
        "Description",
        "Status",
        "Category",
        "RAG collection",
        "Tools",
        "Data sources",
        "Owner",
        "Last edit",
      ]);
      const columns = await grid.evaluate(
        (node) => getComputedStyle(node).gridTemplateColumns.split(" ").length,
      );
      expect(columns).toBe(width < 600 ? 1 : 2);
      expect(
        await panel.evaluate(
          (node) => node.scrollWidth <= node.clientWidth + 1,
        ),
      ).toBe(true);
      await page.screenshot({
        path: testInfo.outputPath(`metadata-${source}-${width}.png`),
        animations: "disabled",
      });
      expect(state.unexpected).toEqual([]);
    });
  }
}

test("collection errors remain local, retry recovers, and zero sources are not linked", async ({
  page,
  context,
}) => {
  const state = await mockApi(context);
  state.metadata = { collection_id: "collection-1", collection_source: "UDP" };
  state.collectionStatus = 500;
  state.utterances = [
    { utterance_id: "one", utterance_text: "Support request" },
  ];
  let finish!: () => void;
  state.collectionWait = new Promise<void>((resolve) => {
    finish = resolve;
  });
  await page.goto(urlFor(directAgent));
  const panel = drawer(page);
  await expect(
    panel.getByRole("status").filter({ hasText: "Loading collection details" }),
  ).toBeVisible();
  await panel.getByRole("button", { name: "Utterances (1)" }).click();
  await expect(panel.getByText("Support request")).toBeVisible();
  finish();
  const error = panel.getByRole("alert");
  await expect(error).toContainText("Unable to load collection details");
  state.collectionStatus = 200;
  state.sourceIds = [];
  const requestsBeforeRetry = state.collectionRequests.length;
  await error.getByRole("link", { name: "Retry" }).click();
  await expect(panel.getByText("Support knowledge")).toBeVisible();
  await expect(error).toHaveCount(0);
  await expect(panel.getByRole("link", { name: /Data sources:/ })).toHaveCount(
    0,
  );
  expect(state.collectionRequests).toHaveLength(requestsBeforeRetry + 1);
  expect(state.unexpected).toEqual([]);
});

for (const width of [1440, 390]) {
  test(`drawer announces loading details at ${width}px`, async ({
    page,
    context,
  }, testInfo) => {
    const state = await mockApi(context);
    let finish!: () => void;
    state.detailsWait = new Promise<void>((resolve) => {
      finish = resolve;
    });
    await page.setViewportSize({ width, height: 900 });
    await page.goto(urlFor(directAgent));
    const panel = drawer(page);
    const status = panel.getByRole("status", {
      name: "Loading coworker skill details...",
    });
    try {
      await expect(status).toHaveAccessibleName(
        "Loading coworker skill details...",
        {
          timeout: 15_000,
        },
      );
      await expect(status).toBeVisible();
      await expect(panel.getByRole("status")).toHaveCount(1);
      await expect(status.getByRole("progressbar")).toHaveCount(0);
      await expect(
        status.getByRole("progressbar", { includeHidden: true }),
      ).toHaveCount(0);
      await expect(status.locator(".MuiSkeleton-root").first()).toBeVisible();
      await expect(
        panel.getByRole("button", { name: "More", exact: true }),
      ).toBeDisabled();
      await expect(
        panel.getByRole("button", { name: "Submit for review" }),
      ).toBeDisabled();
      await page.screenshot({
        path: testInfo.outputPath(`drawer-loading-${width}.png`),
        animations: "disabled",
      });
    } finally {
      finish();
    }
    await expect(
      panel.getByRole("heading", { name: directAgent.skill_name }),
    ).toBeVisible();
    await expect(status).toHaveCount(0);
    expect(state.unexpected).toEqual([]);
  });
}

for (const width of [1440, 390, 320]) {
  test(`drawer footer menu supports keyboard navigation and fits at ${width}px`, async ({
    page,
    context,
  }, testInfo) => {
    const state = await mockApi(context);
    state.agentStatus = "pending";
    await page.setViewportSize({ width, height: 900 });
    await page.goto(width < 768 ? urlFor(agents[0]) : "/coworker-skills");
    const link = page.getByRole("link", {
      name: agents[0].skill_name,
      exact: true,
    });
    if (width >= 768) await link.click();
    const panel = drawer(page);
    const cancel = panel.getByRole("button", { name: "Cancel", exact: true });
    const more = panel.getByRole("button", { name: "More", exact: true });
    const submit = panel.getByRole("button", {
      name: "Submit for review",
      exact: true,
    });
    await expect(more).toBeEnabled({ timeout: 15_000 });
    await expect(submit).toBeDisabled();
    await cancel.focus();
    await page.keyboard.press("Tab");
    await expect(more).toBeFocused();
    const triggerBounds = await more.boundingBox();
    await more.press("Enter");
    const menu = page.getByRole("menu");
    await expect(menu.getByRole("menuitem")).toHaveText([
      "Edit coworker skill",
      "Withdraw from review",
      "Eval testing",
      "Play with coworker skill",
      "Add co-owners",
    ]);
    await expect(
      menu.getByRole("menuitem", { name: "Withdraw from review" }),
    ).toBeDisabled();
    await expect(
      menu.getByRole("menuitem", { name: "Eval testing" }),
    ).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(
      menu.getByRole("menuitem", { name: "Play with coworker skill" }),
    ).toBeFocused();
    const popupBounds = await menu.locator("..").boundingBox();
    expect(popupBounds).not.toBeNull();
    expect(triggerBounds).not.toBeNull();
    expect(popupBounds!.y).toBeGreaterThanOrEqual(0);
    expect(popupBounds!.y + popupBounds!.height).toBeLessThanOrEqual(
      triggerBounds!.y + 1,
    );
    await page.screenshot({
      path: testInfo.outputPath(`footer-menu-${width}.png`),
      animations: "disabled",
    });
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(more).toBeFocused();
    await expect(page).toHaveURL(urlFor(agents[0]));
    const bounds = await Promise.all([
      cancel.boundingBox(),
      more.boundingBox(),
      submit.boundingBox(),
    ]);
    for (const box of bounds) {
      expect(box).not.toBeNull();
      expect(box!.x).toBeGreaterThanOrEqual(0);
      expect(box!.x + box!.width).toBeLessThanOrEqual(width);
      expect(box!.y + box!.height).toBeLessThanOrEqual(900);
    }
    for (let index = 1; index < bounds.length; index++) {
      const previous = bounds[index - 1]!;
      const current = bounds[index]!;
      expect(
        current.x >= previous.x + previous.width ||
          current.y >= previous.y + previous.height,
      ).toBe(true);
    }
    await page.screenshot({
      path: testInfo.outputPath(`footer-${width}.png`),
      animations: "disabled",
    });
    await cancel.click();
    await expect(page).toHaveURL("/coworker-skills");
    if (width >= 768) await expect(link).toBeFocused();
    else
      await expect(
        page.getByRole("heading", { name: "Coworker skills (25)" }),
      ).toBeFocused();
    expect(state.unexpected).toEqual([]);
  });
}

for (const action of ["Eval testing", "Play with coworker skill"]) {
  test(`drawer ${action} supports keyboard selection and opens testing`, async ({
    page,
    context,
  }) => {
    await mockApi(context);
    await page.goto(urlFor(directAgent));
    const panel = drawer(page);
    const more = panel.getByRole("button", { name: "More", exact: true });
    await expect(more).toBeEnabled({ timeout: 15_000 });
    await more.focus();
    await more.press("Enter");
    const menu = page.getByRole("menu", { name: "More" });
    await expect(menu.getByRole("menuitem")).toHaveText([
      "Edit coworker skill",
      "Clone coworker skill",
      "Eval testing",
      "Play with coworker skill",
      "Add co-owners",
    ]);
    await expect(
      menu.getByRole("menuitem", { name: "Edit coworker skill" }),
    ).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    if (action === "Play with coworker skill")
      await page.keyboard.press("ArrowDown");
    await expect(menu.getByRole("menuitem", { name: action })).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(
      action === "Play with coworker skill" ? "/play" : "/datasets",
      { timeout: 15_000 },
    );
    await expect(menu).toBeHidden();
  });
}

test("name links preserve the list across history, cancel, close, and Escape", async ({
  page,
  context,
}) => {
  const state = await mockApi(context);
  await page.goto("/coworker-skills?keep=yes");
  const link = page.getByRole("link", {
    name: agents[0].skill_name,
    exact: true,
  });
  await expect(link).toHaveAttribute("href", `${urlFor(agents[0])}?keep=yes`);
  await link.focus();
  await link.press("Enter");
  await expect(page).toHaveURL(`${urlFor(agents[0])}?keep=yes`);
  await expect(drawer(page)).toBeVisible();
  await page.goBack();
  await expect(drawer(page)).not.toBeVisible();
  await expect(link).toBeFocused();
  await page.goForward();
  await expect(drawer(page)).toBeVisible();
  await drawer(page)
    .getByRole("button", { name: "Cancel", exact: true })
    .click();
  await expect(page).toHaveURL("/coworker-skills?keep=yes");
  for (const closeMethod of ["escape", "close"]) {
    await link.click();
    await expect(drawer(page)).toBeVisible();
    if (closeMethod === "escape") await page.keyboard.press("Escape");
    else await drawer(page).getByRole("button", { name: /close/i }).click();
    await expect(page).toHaveURL("/coworker-skills?keep=yes");
    await expect(link).toBeFocused();
  }
  expect(state.unexpected).toEqual([]);
});

test("closing the drawer never flashes an unavailable-agent alert", async ({
  page,
  context,
}) => {
  await mockApi(context);
  await page.goto("/coworker-skills");
  for (const method of ["close", "cancel", "escape", "back"]) {
    await page
      .getByRole("link", { name: agents[0].skill_name, exact: true })
      .click();
    const panel = drawer(page);
    await expect(
      panel.getByRole("heading", { name: agents[0].skill_name }),
    ).toBeVisible();
    const alertsDuringClose = panel.evaluate(
      (element) =>
        new Promise<string[]>((resolve) => {
          const alerts: string[] = [];
          const observer = new MutationObserver(() => {
            alerts.push(
              ...Array.from(element.querySelectorAll('[role="alert"]')).map(
                (alert) => alert.textContent ?? "",
              ),
            );
            if (!element.isConnected) {
              observer.disconnect();
              resolve(alerts);
            }
          });
          observer.observe(document.body, {
            childList: true,
            subtree: true,
            attributes: true,
          });
        }),
    );
    if (method === "back") await page.goBack();
    else if (method === "escape") await page.keyboard.press("Escape");
    else
      await panel
        .getByRole("button", {
          name: method === "close" ? "Close details" : "Cancel",
          exact: true,
        })
        .click();
    await expect(page).toHaveURL("/coworker-skills");
    expect(await alertsDuringClose).toEqual([]);
  }
});

test("direct links and refresh work outside the visible page; close replaces the URL", async ({
  page,
  context,
}) => {
  const state = await mockApi(context);
  await page.goto("/signin");
  await page.goto(`${urlFor(directAgent)}?keep=yes`);
  await expect(
    drawer(page).getByRole("heading", { name: "Direct agent" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    drawer(page).getByRole("heading", { name: "Direct agent" }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL("/coworker-skills?keep=yes");
  await expect(
    page.getByRole("heading", { name: "Coworker skills (25)" }),
  ).toBeFocused();
  expect(state.unexpected).toEqual([]);
});

test("opens a real details link in a new tab", async ({ page, context }) => {
  const state = await mockApi(context);
  await page.goto("/coworker-skills");
  const newPage = context.waitForEvent("page");
  await page
    .getByRole("link", { name: agents[0].skill_name, exact: true })
    .click({ button: "middle" });
  const tab = await newPage;
  await expect(tab).toHaveURL(urlFor(agents[0]));
  await expect(drawer(tab)).toBeVisible();
  await expect(page).toHaveURL("/coworker-skills");
  await tab.close();
  expect(state.unexpected).toEqual([]);
});

test("malformed IDs do not fetch; missing agents show a disabled edit action", async ({
  page,
  context,
}) => {
  const state = await mockApi(context);
  await page.goto("/coworker-skills/not-a-uuid");
  await expect(drawer(page).getByRole("alert")).toContainText("does not exist");
  expect(state.details).toEqual([]);
  await expect(
    drawer(page).getByRole("button", { name: "Submit for review" }),
  ).toBeDisabled();
  await expect(
    drawer(page).getByRole("button", { name: "More", exact: true }),
  ).toBeDisabled();
  await page.goto("/coworker-skills/00000000-0000-4000-8000-000000000099");
  await expect(drawer(page).getByRole("alert")).toContainText("does not exist");
  expect(state.details).toHaveLength(1);
  expect(state.unexpected).toEqual([]);
});

test("loading, retry, and ownership checks use fetched details", async ({
  page,
  context,
}) => {
  const state = await mockApi(context);
  state.status = 500;
  state.canEdit = false;
  await page.goto(urlFor(directAgent));
  await expect(drawer(page).getByRole("alert")).toContainText(
    "Please try again",
  );
  await expect(
    drawer(page).getByRole("button", { name: "More", exact: true }),
  ).toBeDisabled();
  state.status = 200;
  state.delay = 500;
  await drawer(page).getByRole("button", { name: "Retry" }).click();
  await expect(
    drawer(page).getByRole("button", { name: "Submit for review" }),
  ).toBeDisabled();
  await expect(
    drawer(page).getByRole("heading", { name: "Direct agent" }),
  ).toBeVisible();
  await drawer(page).getByRole("button", { name: "More", exact: true }).click();
  await expect(
    page.getByRole("menuitem", { name: "Edit coworker skill" }),
  ).toBeDisabled();
  expect(state.unexpected).toEqual([]);
});

test("keeps search, pagination, and list scroll after drawer navigation", async ({
  page,
  context,
}) => {
  const state = await mockApi(context);
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.goto("/coworker-skills?status=draft");
  const search = page.getByRole("searchbox");
  await search.fill("Support agent 0");
  await expect(page.getByText("1-9 of 9 rows", { exact: true })).toBeVisible();
  await search.fill("Support");
  await expect(
    page.getByText("1-10 of 25 rows", { exact: true }),
  ).toBeVisible();
  const next = page.getByRole("button", { name: /next page/i });
  await next.click();
  const link = page.getByRole("link", {
    name: agents[19].skill_name,
    exact: true,
  });
  await expect(link).toBeVisible();
  const table = page.getByRole("table");
  const before = await table.elementHandle();
  await link.scrollIntoViewIfNeeded();
  const main = page.locator("main").last();
  const scrollTop = await main.evaluate((node) => node.scrollTop);
  expect(scrollTop).toBeGreaterThan(0);
  await link.click();
  await expect(drawer(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(link).toBeFocused();
  await expect(search).toHaveValue("Support");
  await expect(page).toHaveURL("/coworker-skills?status=draft");
  expect(await main.evaluate((node) => node.scrollTop)).toBe(scrollTop);
  expect(
    await table.evaluate((node, original) => node === original, before),
  ).toBe(true);
  expect(state.unexpected).toEqual([]);
});

test("limits My Coworker Skills to owned agents for a super admin", async ({
  page,
  context,
}) => {
  const state = await mockApi(context);
  state.isSuperAdmin = true;
  state.ownedSkillIds = [agents[0].skill_id];

  await page.goto("/coworker-skills?owner=mine");

  await expect(
    page.getByRole("link", { name: agents[0].skill_name, exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: agents[1].skill_name, exact: true }),
  ).toHaveCount(0);
  await expect(page.getByText("1-1 of 1 rows", { exact: true })).toBeVisible();
  expect(state.unexpected).toEqual([]);
});

for (const width of [1440, 390]) {
  test(`drawer fits viewport and traps keyboard focus at ${width}px`, async ({
    page,
    context,
  }, testInfo) => {
    await mockApi(context);
    await page.setViewportSize({ width, height: 900 });
    await page.goto(urlFor(directAgent));
    await expect(
      drawer(page).getByRole("heading", { name: "Direct agent" }),
    ).toBeVisible();
    const expectedWidth = await page.evaluate(() =>
      Math.min(
        64 * parseFloat(getComputedStyle(document.documentElement).fontSize),
        window.innerWidth,
      ),
    );
    await expect
      .poll(async () => (await drawer(page).boundingBox())?.width)
      .toBeCloseTo(expectedWidth, 0);
    await expect
      .poll(async () => {
        const bounds = await drawer(page).boundingBox();
        return (
          bounds !== null &&
          bounds.x >= 0 &&
          bounds.x + bounds.width <= width + 1
        );
      })
      .toBe(true);
    await expect(
      drawer(page).getByRole("button", { name: /Escalation Rule/ }),
    ).toHaveCount(0);
    for (const name of ["System Instruction", "Utterances (0)"]) {
      const toggle = drawer(page).getByRole("button", { name, exact: true });
      const accordion = toggle.locator(
        "xpath=ancestor::*[@data-ods-variant][1]",
      );
      await expect(accordion).toHaveAttribute("data-ods-variant", "default");
      await expect(accordion).toHaveCSS("border-bottom-width", "0px");
      await expect(toggle).toHaveAttribute("aria-expanded", "false");
      await toggle.click();
      await expect(toggle).toHaveAttribute("aria-expanded", "true");
      await expect(accordion).toHaveCSS("border-bottom-width", "0px");
      await toggle.click();
      await expect(toggle).toHaveAttribute("aria-expanded", "false");
    }
    await drawer(page).getByRole("button", { name: "Cancel" }).focus();
    await page.keyboard.press("Tab");
    expect(
      await drawer(page).evaluate((node) =>
        node.contains(document.activeElement),
      ),
    ).toBe(true);
    await page.screenshot({ path: testInfo.outputPath(`drawer-${width}.png`) });
  });
}
