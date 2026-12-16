import { expect, test, type Locator, type Page } from "@playwright/test";
import { config } from "dotenv";
import { encode } from "next-auth/jwt";
import type {
  apiClient,
  BulkDeleteUtterancesRequest,
  BulkDeleteUtterancesResponse,
  CheckCollisionsResponse,
  DeleteUtteranceResponse,
  SkillResponse,
} from "@/lib/apiClient";
import { formatDate } from "@/features/skills/format-date";

const skillId = "00000000-0000-4000-8000-000000000101";
const readyMessage =
  'The utterance collision for the "IT support" coworker skill is ready';
const readyToast = (page: Page) =>
  page.getByRole("status").filter({
    has: page.getByRole("link", { name: "View details" }),
  });
const skill: SkillResponse = {
  skill_id: skillId,
  skill_name: "IT support",
  skill_description: "Help employees with IT requests",
  category_id: "00000000-0000-4000-8000-000000000201",
  category_name: "IT",
  system_prompt_name: "it-support",
  created_at: "2026-09-17T00:00:00Z",
  updated_at: "2026-09-17T00:00:00Z",
  utterances: Array.from({ length: 12 }, (_, index) => ({
    utterance_id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, "0")}`,
    utterance_text: `IT request ${index + 1}`,
    created_by: `creator.${index + 1}@okta.com`,
    last_updated_by: `editor.${index + 1}@okta.com`,
    updated_at: "2026-03-05T14:30:00Z",
  })),
};

async function mockApi(
  page: Page,
  canEdit = true,
  collisionGate?: Promise<number>,
  initialSkill: SkillResponse = skill,
) {
  const saved = structuredClone(initialSkill);
  const deletions: string[] = [];
  const bulkDeletions: string[][] = [];
  const batchState = {
    failAt: 0,
    waitAt: 0,
    wait: undefined as Promise<void> | undefined,
  };
  const collectionRequests: string[] = [];
  const unexpected: string[] = [];
  const updateState = {
    status: 200,
    updatedAt: "2026-03-05T14:30:00Z",
  };
  const saveState = {
    status: 200,
    requests: [] as Parameters<typeof apiClient.skills.update>[0]["body"][],
    wait: undefined as Promise<void> | undefined,
  };
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    let body: unknown;
    if (path === "/api/auth/session") {
      body = {
        user: { id: "e2e", name: "E2E User", email: "e2e@okta.com" },
        expires: "2099-01-01T00:00:00Z",
      };
    } else if (path === "/api/rbac/access") {
      body = {
        isSuperAdmin: false,
        email: "e2e@okta.com",
        ownership: { skill: canEdit ? [skillId] : [] },
        policies: {
          "skill:edit": {
            allowed: canEdit,
            filterByOwner: true,
            skillNames: [],
          },
        },
      };
    } else if (path === `/api/studio/skills/${skillId}/prompt`) {
      body = { prompt: "Help employees with IT requests." };
    } else if (path === "/api/studio/skills/categories") {
      body = [{ category_id: skill.category_id, category_name: "IT" }];
    } else if (
      path === `/api/studio/skills/${skillId}` &&
      request.method() === "GET"
    ) {
      body = saved;
    } else if (
      path === `/api/studio/skills/${skillId}` &&
      request.method() === "PUT"
    ) {
      const update: Parameters<typeof apiClient.skills.update>[0]["body"] =
        request.postDataJSON();
      saveState.requests.push(update);
      await saveState.wait;
      if (saveState.status !== 200) {
        await route.fulfill({
          status: saveState.status,
          json: { detail: "Draft save failed" },
        });
        return;
      }
      saved.skill_name = update.skill_name ?? saved.skill_name;
      saved.skill_description =
        update.skill_description ?? saved.skill_description;
      saved.utterances = (update.utterances ?? []).map(
        (utterance_text, index) => ({
          utterance_id: `00000000-0000-4000-8000-${String(saveState.requests.length * 100 + index).padStart(12, "0")}`,
          utterance_text,
          created_by: "e2e@okta.com",
        }),
      );
      body = saved;
    } else if (path === "/api/studio/skills" && request.method() === "GET") {
      body = [saved];
    } else if (path === "/api/studio/skills/check-collisions") {
      expect(request.method()).toBe("POST");
      if (collisionGate) {
        const status = await collisionGate;
        if (status !== 200) {
          await route.fulfill({ status, json: { detail: "Check failed" } });
          return;
        }
      }
      body = {
        description_checked: true,
        utterances_checked: true,
        description_collisions: [],
        utterance_collisions: [
          {
            utterance_id: saved.utterances![0].utterance_id,
            utterance_text: saved.utterances![0].utterance_text,
            matched_skill_id: "other-agent",
            matched_skill_name: "Other agent",
            matched_utterance_id: "other-agents-utterance",
            matched_utterance_text: "Help with IT",
            similarity: 0.9,
            owners: [{ name: "Test Owner", email: "test@okta.com" }],
          },
        ],
      } satisfies CheckCollisionsResponse;
    } else if (
      path === "/api/studio/skills/name-exists" &&
      request.method() === "HEAD"
    ) {
      await route.fulfill({ status: 404 });
      return;
    } else if (
      path === `/api/studio/skills/${skillId}/utterances/bulk-delete` &&
      request.method() === "POST"
    ) {
      const { utterance_ids }: BulkDeleteUtterancesRequest =
        request.postDataJSON();
      bulkDeletions.push(utterance_ids);
      if (bulkDeletions.length === batchState.waitAt) await batchState.wait;
      if (
        utterance_ids.length > 500 ||
        bulkDeletions.length === batchState.failAt
      ) {
        await route.fulfill({
          status: utterance_ids.length > 500 ? 422 : 500,
          json: { detail: "Batch deletion failed" },
        });
        return;
      }
      const deletedIds = saved
        .utterances!.filter((item) => utterance_ids.includes(item.utterance_id))
        .map((item) => item.utterance_id);
      saved.utterances = saved.utterances!.filter(
        (item) => !utterance_ids.includes(item.utterance_id),
      );
      body = {
        success: true,
        deleted_utterance_ids: deletedIds,
      } satisfies BulkDeleteUtterancesResponse;
    } else if (
      path.startsWith(`/api/studio/skills/${skillId}/utterances/`) &&
      request.method() === "PATCH"
    ) {
      if (updateState.status !== 200) {
        await route.fulfill({
          status: updateState.status,
          json: { detail: "Unable to update this utterance" },
        });
        return;
      }
      const {
        utterance_text,
      }: Parameters<typeof apiClient.skills.updateUtterance>[0]["body"] =
        request.postDataJSON();
      const utterance = saved.utterances!.find((item) =>
        path.endsWith(item.utterance_id),
      );
      expect(utterance).toBeDefined();
      Object.assign(utterance!, {
        utterance_text,
        updated_at: updateState.updatedAt,
      });
      body = utterance;
    } else if (
      path.startsWith(`/api/studio/skills/${skillId}/utterances/`) &&
      request.method() === "DELETE"
    ) {
      const id = path.split("/").at(-1)!;
      const utterance = saved.utterances!.find(
        (item) => item.utterance_id === id,
      );
      expect(utterance).toBeDefined();
      expect(request.postData()).toBeNull();
      deletions.push(id);
      saved.utterances = saved.utterances!.filter(
        (item) => item.utterance_id !== id,
      );
      body = { success: true, ...utterance! } satisfies DeleteUtteranceResponse;
    } else if (
      [
        "/api/studio/skills/categories",
        "/api/fastapi/tools",
        "/api/fastapi/collections",
        "/api/studio/tools",
        "/api/studio/collections",
        "/api/studio/rag/collections",
        "/api/studio/rag/data-sources",
      ].includes(path) &&
      request.method() === "GET"
    ) {
      if (path.includes("collections") || path.endsWith("/rag/data-sources")) {
        collectionRequests.push(path);
      }
      body = [];
    } else {
      unexpected.push(`${request.method()} ${path}`);
      await route.fulfill({
        status: 501,
        json: { detail: "Unmocked E2E request" },
      });
      return;
    }
    await route.fulfill({ json: body });
  });
  return {
    saved,
    batchState,
    deletions,
    bulkDeletions,
    unexpected,
    collectionRequests,
    updateState,
    saveState,
  };
}

async function openStep(page: Page, step = "set-utterances") {
  await page.goto(`/e2e/expert-agent-edit/${skillId}?step=${step}`);
}

test.describe("collision progress across edit steps", () => {
  test.setTimeout(90_000);
  test.beforeEach(async ({ context, baseURL }) => {
    config({ path: ".env.local" });
    test.skip(
      !baseURL ||
        !["localhost", "127.0.0.1"].includes(new URL(baseURL).hostname),
      "Requires local server",
    );
    const secret = process.env.NEXTAUTH_SECRET;
    test.skip(!secret, "Requires local NEXTAUTH_SECRET");
    const name = "authjs.session-token";
    await context.addCookies([
      {
        name,
        url: baseURL!,
        httpOnly: true,
        sameSite: "Lax",
        value: await encode({
          secret: secret!,
          salt: name,
          token: {
            sub: "e2e",
            email: "e2e@okta.com",
            accessTokenExpires: Date.now() + 3600_000,
          },
        }),
      },
    ]);
  });

  test("edit initial loading shows a workflow shimmer before the form", async ({
    page,
  }) => {
    await mockApi(page);
    let release!: () => void;
    const pending = new Promise<void>((resolve) => {
      release = resolve;
    });
    await page.route(`**/api/studio/skills/${skillId}`, async (route) => {
      await pending;
      await route.fallback();
    });
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    try {
      await page.goto(`/coworker-skills/${skillId}/edit`);
      const loading = page.getByRole("status", {
        name: "Loading coworker skill...",
      });
      await expect(loading).toBeVisible();
      await expect(
        loading.getByRole("progressbar", { includeHidden: true }),
      ).toHaveCount(0);
      await expect(loading.locator(".MuiSkeleton-root").first()).toBeVisible();
      await loading
        .getByRole("link", { name: "Back to Coworker skills" })
        .focus();
      await expect(loading.getByRole("link")).toBeFocused();
      await page.screenshot({ path: "/tmp/edit-agent-skeleton-desktop.png" });
      await page.setViewportSize({ width: 720, height: 500 });
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({ path: "/tmp/edit-agent-skeleton-short.png" });
    } finally {
      release();
    }
    await expect(
      page.getByRole("textbox", { name: "Coworker skill name" }),
    ).toHaveValue(skill.skill_name);
    await expect(
      page.getByRole("status", { name: "Loading coworker skill..." }),
    ).toHaveCount(0);
  });

  for (const width of [1440, 390]) {
    test(`MCP tools render the tool table at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      const state = await mockApi(page);
      await page.route("**/api/studio/tools", async (route) => {
        await route.fulfill({
          json: [
            {
              id: "service-now",
              mcpServerName: "ServiceNow",
              mcpUrl: "https://mcp.example.com/service-now",
              name: "servicenow",
              status: "active",
              toolCount: 1,
              toolNames: ["prepare_hr_case"],
              toolDetails: [
                {
                  name: "prepare_hr_case",
                  description: "Prepare an HR case for review.",
                  inputSchema: {
                    properties: {
                      employeeId: {
                        description: "Employee identifier",
                        type: "string",
                      },
                    },
                  },
                },
              ],
            },
            {
              id: "kendra",
              mcpServerName: "Kendra MCP",
              mcpUrl: "https://mcp.example.com/kendra",
              name: "Kendra MCP",
              status: "active",
              toolCount: 1,
              toolNames: ["KendraSearch"],
              toolDetails: [
                {
                  name: "KendraSearch",
                  description: "Search Kendra.",
                  inputSchema: { properties: {} },
                },
              ],
            },
          ],
        });
      });

      await openStep(page, "mcp-tools");
      for (const column of ["Tool name", "Server name", "Status"]) {
        await expect(
          page.getByRole("columnheader", { name: column }),
        ).toBeVisible();
      }
      // BTGAI-4145: no description or parameters while creating or editing a coworker skill.
      for (const column of ["Description", "Parameters"]) {
        await expect(
          page.getByRole("columnheader", { name: column }),
        ).toHaveCount(0);
      }
      await expect(page.getByText("servicenow", { exact: true })).toBeVisible();
      await expect(
        page.getByText("prepare-hr-case", { exact: true }),
      ).toBeVisible();
      await expect(page.getByText("Kendra MCP", { exact: true })).toBeVisible();

      const firstRow = page
        .getByRole("row")
        .filter({ has: page.getByText("servicenow", { exact: true }) });
      await expect(
        firstRow.getByRole("button", { name: "Expand" }),
      ).toHaveCount(0);
      await expect(
        page.getByText("Employee identifier", { exact: true }),
      ).toHaveCount(0);
      await expect(
        page.getByText("Prepare an HR case for review."),
      ).toHaveCount(0);

      const checkbox = firstRow.getByRole("checkbox");
      await checkbox.check();
      await expect(checkbox).toBeChecked();

      const bounds = await page.evaluate(() => ({
        clientWidth: document.documentElement.clientWidth,
        scrollWidth: document.documentElement.scrollWidth,
      }));
      expect(bounds.scrollWidth).toBeLessThanOrEqual(bounds.clientWidth);
      await page.screenshot({
        animations: "disabled",
        fullPage: true,
        path: `/tmp/mcp-tools-table-${width}.png`,
      });
      expect(state.unexpected).toEqual([]);
    });
  }

  for (const status of ["active", "approved", "ready"] as const) {
    test(`direct edit URL keeps a ${status} coworker skill read-only`, async ({
      page,
    }) => {
      await mockApi(page, true, undefined, { ...skill, status });

      await page.goto(`/coworker-skills/${skillId}/edit`);

      await expect(page.getByRole("alert", { name: "error" })).toContainText(
        "Active and approved coworker skills cannot be edited.",
      );
      await expect(
        page.getByRole("textbox", { name: "Coworker skill name" }),
      ).toHaveCount(0);
    });
  }

  test("collision severity badge is centered beneath its header", async ({
    page,
  }) => {
    await mockApi(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`/coworker-skills/${skillId}/edit?step=set-utterances`);
    await page
      .getByRole("button", { name: "Check collisions", exact: true })
      .click();
    const badge = page.getByText("High: 90%", { exact: true }).first();
    await expect(badge).toBeVisible();
    await badge.scrollIntoViewIfNeeded();
    const cell = badge.locator("xpath=ancestor::td[1]");
    const header = page.getByRole("columnheader", {
      name: /Collision/i,
    });
    const badgeBounds = await badge.boundingBox();
    const cellBounds = await cell.boundingBox();
    const headerBounds = await header.boundingBox();
    expect(
      Math.abs(
        badgeBounds!.x +
          badgeBounds!.width / 2 -
          (cellBounds!.x + cellBounds!.width / 2),
      ),
    ).toBeLessThan(1);
    expect(
      Math.abs(
        badgeBounds!.x +
          badgeBounds!.width / 2 -
          (headerBounds!.x + headerBounds!.width / 2),
      ),
    ).toBeLessThan(1);
    const clearBadge = page.getByText("No collision", { exact: true }).first();
    const clearBounds = await clearBadge.boundingBox();
    expect(
      Math.abs(
        clearBounds!.x +
          clearBounds!.width / 2 -
          (headerBounds!.x + headerBounds!.width / 2),
      ),
    ).toBeLessThan(1);
    const modifiedHeader = page.getByRole("columnheader", {
      name: /Last modified on/i,
    });
    const modifiedCell = cell
      .locator("..")
      .getByRole("cell", { name: /03\/05\/2026/ });
    const dateText = modifiedCell.getByText(/03\/05\/2026/);
    await expect(dateText).toBeVisible();
    const dateBounds = await dateText.boundingBox();
    const modifiedHeaderBounds = await modifiedHeader.boundingBox();
    expect(
      Math.abs(
        dateBounds!.x +
          dateBounds!.width / 2 -
          (modifiedHeaderBounds!.x + modifiedHeaderBounds!.width / 2),
      ),
    ).toBeLessThan(1);
    await page.screenshot({ path: "/tmp/utterance-severity-centered.png" });
  });

  for (const width of [1440, 1280, 1024]) {
    test(`collision toolbar stays visible and works at ${width}px`, async ({
      page,
    }, testInfo) => {
      await page.setViewportSize({ width, height: 1000 });
      await mockApi(page);
      await page.goto(`/coworker-skills/${skillId}/edit?step=set-utterances`);
      const check = page.getByRole("button", {
        name: "Check collisions",
        exact: true,
      });
      await expect(check).toBeEnabled();
      const bounds = await check.boundingBox();
      expect(bounds).not.toBeNull();
      expect(bounds!.x).toBeGreaterThanOrEqual(0);
      expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width);
      await check.scrollIntoViewIfNeeded();
      await expect(check).toBeInViewport();
      await page.screenshot({
        path: testInfo.outputPath(`collision-toolbar-${width}.png`),
      });
      await check.click();
      await expect(readyToast(page)).toBeVisible();
    });
  }

  test("the list Edit action opens the new stepper at the canonical edit URL", async ({
    page,
  }) => {
    const state = await mockApi(page);
    await page.goto("/coworker-skills");
    await page.getByRole("button", { name: "Coworker skill actions" }).click();
    await page
      .getByRole("menuitem", { name: "Edit coworker skill", exact: true })
      .click();
    await expect(page).toHaveURL(`/coworker-skills/${skillId}/edit`);
    await expect(
      page.getByRole("textbox", { name: "Coworker skill name" }),
    ).toHaveValue("IT support");
    await page
      .getByRole("button", { name: "Set utterances", exact: true })
      .click();
    await expect(
      page.getByRole("textbox", { name: "Add utterances" }),
    ).toBeVisible();
    expect(state.unexpected).toEqual([]);
  });

  for (const flow of ["create", "edit"] as const) {
    for (const width of [1280, 390]) {
      test(`owner lookup supports keyboard multi-select in ${flow} at ${width}px`, async ({
        page,
      }) => {
        await page.setViewportSize({ width, height: 900 });
        const state = await mockApi(page);
        const requests: string[] = [];
        let failAlex = true;
        let releaseSearch!: () => void;
        const searchGate = new Promise<void>((resolve) => {
          releaseSearch = resolve;
        });
        await page.route("**/api/studio/users/search?*", async (route) => {
          const params = new URL(route.request().url()).searchParams;
          expect(params.get("limit")).toBe("20");
          const q = params.get("q")!;
          requests.push(q);
          if (q === "vic") await searchGate;
          if (q === "alex" && failAlex) {
            failAlex = false;
            await route.fulfill({
              status: 503,
              json: { detail: "Directory unavailable" },
            });
            return;
          }
          await route.fulfill({
            json: {
              users:
                q === "vic"
                  ? [
                      { fullName: "E2E User", email: "e2e@okta.com" },
                      {
                        fullName: "Victoria Garcia",
                        email: "victoria@okta.com",
                      },
                      {
                        fullName: "Victoria Duplicate",
                        email: "VICTORIA@okta.com",
                      },
                      { fullName: "Missing Email", email: null },
                    ]
                  : q === "alex"
                    ? [{ fullName: "Alex Chen", email: "alex@okta.com" }]
                    : [],
            },
          });
        });
        if (flow === "edit") {
          await page.goto(`/coworker-skills/${skillId}/edit?step=add-user`);
        } else {
          await page.goto("/coworker-skills/create");
          await page
            .getByRole("textbox", { name: "Coworker skill name" })
            .fill("Owner lookup agent");
          await page
            .getByRole("textbox", { name: "Description", exact: true })
            .fill("Help with IT requests");
          await page.getByRole("combobox", { name: "Category" }).click();
          await page.getByRole("option", { name: "IT", exact: true }).click();
          await page
            .getByRole("textbox", { name: "System instruction", exact: true })
            .fill("Help employees");
          await page.getByRole("button", { name: "Next", exact: true }).click();
          await page
            .getByRole("textbox", { name: "Add utterances" })
            .fill(
              Array.from(
                { length: 10 },
                (_, index) => `Help request ${index}`,
              ).join("\n"),
            );
          await page.getByRole("button", { name: "Add", exact: true }).click();
          await page.getByRole("button", { name: "Next", exact: true }).click();
          await page
            .getByRole("heading", {
              name: "Choose MCP tool (optional)",
              exact: true,
            })
            .waitFor();
          await page.getByRole("button", { name: "Next", exact: true }).click();
          await page
            .getByRole("heading", {
              name: "Choose data collections (optional)",
              exact: true,
            })
            .waitFor();
          await page.getByRole("button", { name: "Next", exact: true }).click();
        }
        const opener = page.getByRole("button", { name: "Add", exact: true });
        await opener.click();
        const dialog = page.getByRole("dialog", { name: "Add co-owners" });
        const input = dialog.getByRole("combobox", { name: "Search users" });
        await expect(input).toBeFocused();
        await page.screenshot({
          animations: "disabled",
          path: `/tmp/co-owner-focus-${flow}-${width}.png`,
        });
        const focusClearance = await input.evaluate((element) => {
          const field = element.closest(".MuiInputBase-root")!;
          const viewport = field.closest(".MuiDialogContent-root")!;
          const fieldBounds = field.getBoundingClientRect();
          const viewportBounds = viewport.getBoundingClientRect();
          return {
            bottom: viewportBounds.bottom - fieldBounds.bottom,
            left: fieldBounds.left - viewportBounds.left,
            right: viewportBounds.right - fieldBounds.right,
          };
        });
        expect(focusClearance.bottom).toBeGreaterThanOrEqual(1);
        expect(focusClearance.left).toBeGreaterThanOrEqual(1);
        expect(focusClearance.right).toBeGreaterThanOrEqual(1);
        await expect(
          dialog.getByRole("button", { name: "Add co-owners", exact: true }),
        ).toBeDisabled();
        await input.fill("v");
        await page.waitForTimeout(350);
        expect(requests).toEqual([]);
        await input.fill("vic");
        try {
          await expect.poll(() => requests).toEqual(["vic"]);
          await expect(dialog.getByRole("status")).toHaveText(
            "Searching users...",
          );
          await expect(dialog.getByRole("status")).toHaveAttribute(
            "aria-live",
            "polite",
          );
          await expect(page.locator(".MuiAutocomplete-loading")).toHaveText(
            "Searching users...",
          );
          await expect(page.getByText(/^Loading/)).toHaveCount(0);
          await page.screenshot({
            path: `/tmp/co-owner-searching-${flow}-${width}.png`,
            animations: "disabled",
          });
          await expect(page.getByRole("option")).toHaveCount(0);
        } finally {
          releaseSearch();
        }
        await expect(page.getByRole("option")).toHaveCount(2);
        await expect(dialog.getByRole("status")).toBeEmpty();
        await expect(
          page.getByRole("option", { name: "E2E User (e2e@okta.com)" }),
        ).toBeDisabled();
        await expect(
          page.getByRole("option", {
            name: "Victoria Garcia (victoria@okta.com)",
          }),
        ).toBeVisible();
        await input.press("Home");
        await expect(input).toHaveAttribute(
          "aria-activedescendant",
          /option-1$/,
        );
        await input.press("Enter");
        await expect(input).toHaveValue("");
        await expect(
          dialog.getByRole("button", { name: "Add co-owners", exact: true }),
        ).toBeEnabled();
        await input.fill("vic");
        await expect(
          page.getByRole("option", {
            name: "Victoria Garcia (victoria@okta.com)",
          }),
        ).toBeDisabled();
        await input.press("Home");
        await input.press("Enter");
        await expect(
          dialog.getByRole("button", {
            name: "Victoria Garcia (victoria@okta.com)",
            exact: true,
          }),
        ).toHaveCount(1);
        await page.screenshot({
          path: `/tmp/owner-disabled-${flow}-${width}.png`,
        });
        await input.fill("alex");
        const error = dialog.getByRole("alert");
        await expect(error).toContainText("Unable to search users");
        await expect(
          dialog.getByText("Victoria Garcia (victoria@okta.com)", {
            exact: true,
          }),
        ).toBeVisible();
        await input.press("Escape");
        await expect(input).toHaveAttribute("aria-invalid", "false");
        await expect(
          dialog.getByText("Unable to search users. Please try again.", {
            exact: true,
          }),
        ).toHaveCount(1);
        await page.screenshot({
          path: `/tmp/owner-lookup-error-${flow}-${width}.png`,
        });
        await error.getByRole("link", { name: "Retry" }).click();
        await expect(error).toHaveCount(0);
        await input.click();
        await expect(
          page.getByRole("option", { name: "Alex Chen (alex@okta.com)" }),
        ).toBeVisible();
        await input.press("Home");
        await input.press("Enter");
        await expect(
          dialog.getByText("Alex Chen (alex@okta.com)", { exact: true }),
        ).toBeVisible();
        await input.press("Escape");
        const fieldBounds = await input.boundingBox();
        const footerBounds = await dialog
          .getByRole("button", { name: "Add co-owners", exact: true })
          .boundingBox();
        expect(fieldBounds).not.toBeNull();
        expect(footerBounds).not.toBeNull();
        expect(
          footerBounds!.y - fieldBounds!.y - fieldBounds!.height,
        ).toBeLessThan(100);
        expect(
          await dialog.evaluate(
            (node) => node.scrollWidth <= node.clientWidth + 1,
          ),
        ).toBe(true);
        await page.screenshot({
          path: `/tmp/owner-lookup-${flow}-${width}.png`,
          fullPage: true,
        });
        await dialog
          .getByRole("button", { name: "Add co-owners", exact: true })
          .click();
        await expect(dialog).toHaveCount(0);
        await expect(
          page
            .getByRole("status")
            .filter({ hasText: "2 owners have been added." }),
        ).toBeVisible();
        await expect(
          page.getByRole("cell", { name: "Victoria Garcia", exact: true }),
        ).toBeVisible();
        await expect(
          page.getByRole("cell", { name: "Alex Chen", exact: true }),
        ).toBeVisible();
        await expect(opener).toBeFocused();
        await opener.click();
        await expect(input).toHaveValue("");
        await expect(
          dialog.getByRole("button", { name: "Add co-owners", exact: true }),
        ).toBeDisabled();
        await input.fill("missing");
        await expect(
          page.getByText("No matching users available to add."),
        ).toBeVisible();
        await input.press("Escape");
        await expect(input).toHaveAttribute("aria-expanded", "false");
        await input.press("Escape");
        await expect(input).toHaveValue("");
        await input.press("Escape");
        await expect(dialog).toHaveCount(0);
        if (flow === "edit") {
          await page
            .getByRole("button", { name: "Save as draft", exact: true })
            .click();
          await expect.poll(() => state.saveState.requests.length).toBe(1);
          expect(state.saveState.requests[0].owners).toEqual([
            "e2e@okta.com",
            "victoria@okta.com",
            "alex@okta.com",
          ]);
          await page
            .getByRole("button", { name: "Review and submit", exact: true })
            .click();
          await expect(
            page.getByRole("listitem").filter({ hasText: "victoria@okta.com" }),
          ).toBeVisible();
          await expect(
            page.getByRole("listitem").filter({ hasText: "alex@okta.com" }),
          ).toBeVisible();
        }
        expect(state.unexpected).toEqual([]);
      });
    }
  }

  test("old edit-new bookmarks redirect to the new canonical editor with step and query intact", async ({
    page,
  }) => {
    const state = await mockApi(page);
    const query = "step=set-utterances&source=list&source=shared";
    await page.goto(`/coworker-skills/${skillId}/edit-new?${query}`);
    await expect(page).toHaveURL(`/coworker-skills/${skillId}/edit?${query}`);
    await expect(
      page.getByRole("textbox", { name: "Add utterances" }),
    ).toBeVisible();
    await page.reload();
    await expect(
      page.getByRole("textbox", { name: "Add utterances" }),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Review and submit", exact: true })
      .click();
    await expect(page).toHaveURL(
      `/coworker-skills/${skillId}/edit?step=review&source=list&source=shared`,
    );
    expect(state.unexpected).toEqual([]);
  });

  test("saving on Review returns to the agent list with the saved-draft banner", async ({
    page,
  }) => {
    const state = await mockApi(page);
    await page.goto(`/coworker-skills/${skillId}/edit?step=review`);
    const navigation = page.waitForRequest((request) => {
      const url = new URL(request.url());
      return (
        url.pathname === "/coworker-skills" &&
        url.searchParams.get("agent-name") === "IT support"
      );
    });
    await page
      .getByRole("button", { name: "Save as draft", exact: true })
      .click();
    expect(new URL((await navigation).url()).searchParams.get("id")).toBe(
      skillId,
    );
    await expect(page).toHaveURL(/\/coworker-skills(?:\?|$)/, {
      timeout: 30000,
    });
    await expect(
      page
        .getByRole("status")
        .filter({ hasText: /IT support.*saved as a draft/i }),
    ).toBeVisible();
    expect(state.saveState.requests).toHaveLength(1);
  });

  for (const status of [200, 500]) {
    test(`keeps the check alive across steps and cleans up after HTTP ${status}`, async ({
      page,
    }) => {
      let finish!: (status: number) => void;
      const gate = new Promise<number>((resolve) => {
        finish = resolve;
      });
      const state = await mockApi(page, true, gate);
      const path = `/coworker-skills/${skillId}/edit`;
      await page.goto(`${path}?step=set-utterances`);
      await expect(
        page.getByRole("columnheader", { name: "Last modified on" }),
      ).toBeVisible();
      await expect(
        page.getByText(formatDate("2026-03-05T14:30:00Z", ""), {
          exact: true,
        }),
      ).toBeVisible();
      await page
        .getByRole("button", { name: "Check collisions", exact: true })
        .click();
      await expect(
        page.getByText(/Checking utterance collisions - this may take/),
      ).toBeVisible();
      await expect(
        page.getByRole("textbox", { name: "Add utterances" }),
      ).not.toBeEditable();
      await expect(
        page.getByRole("button", { name: "Edit", exact: true }).first(),
      ).toBeDisabled();
      await page
        .getByRole("button", { name: "Review and submit", exact: true })
        .click();
      await expect(page).toHaveURL(`${path}?step=review`);
      await expect(
        page.getByText(/Utterance collision check is currently running/),
      ).toBeVisible();
      await expect(
        page.getByRole("button", { name: "Save as draft" }),
      ).toBeDisabled();
      await expect(
        page.getByRole("button", { name: "Submit coworker skill" }),
      ).toBeDisabled();
      await expect(
        page.getByText(formatDate("2026-03-05T14:30:00Z", ""), {
          exact: true,
        }),
      ).toBeVisible();
      await page
        .getByRole("button", {
          name: "Add coworker skill profile",
          exact: true,
        })
        .click();
      await expect(
        page.getByRole("textbox", { name: "Coworker skill name" }),
      ).not.toBeEditable();
      await expect(
        page.getByRole("textbox", { name: "Description", exact: true }),
      ).not.toBeEditable();
      await page
        .getByRole("button", { name: "Review and submit", exact: true })
        .click();
      await page.getByRole("link", { name: "Back to Coworker skills" }).click();
      await expect(
        page.getByRole("dialog", { name: "Leave collision check?" }),
      ).toBeVisible();
      await page
        .getByRole("button", { name: "Stay here", exact: true })
        .click();
      await expect(page).toHaveURL(`${path}?step=review`);
      await page.getByRole("link", { name: "Back to Coworker skills" }).click();
      await expect(
        page.getByRole("dialog", { name: "Leave collision check?" }),
      ).toBeVisible();
      finish(status);
      await expect(
        page.getByRole("dialog", { name: "Leave collision check?" }),
      ).not.toBeVisible();
      await expect(
        page.getByText(/Utterance collision check is currently running/),
      ).not.toBeVisible();
      await expect(
        page.getByRole("button", { name: "Save as draft" }),
      ).toBeEnabled();
      await expect(
        page.getByRole("button", { name: "Submit coworker skill" }),
      ).toBeDisabled();
      if (status === 500) {
        await expect(
          page.getByText(/Unable to check utterance collisions/),
        ).toBeVisible();
        await expect(readyToast(page)).toHaveCount(0);
        await page
          .getByRole("button", { name: "Set utterances", exact: true })
          .click();
        await expect(
          page.getByRole("button", { name: "Check collisions", exact: true }),
        ).toBeEnabled();
        await expect(
          page.getByRole("textbox", { name: "Add utterances" }),
        ).toBeEditable();
        expect(state.unexpected).toEqual([]);
        return;
      }
      await expect(readyToast(page)).toContainText(readyMessage);
      const notification = page
        .getByRole("status")
        .filter({ has: page.getByRole("link", { name: "View details" }) });
      await expect(notification).toHaveCount(1);
      await expect
        .poll(async () => (await notification.boundingBox())?.y ?? Infinity)
        .toBeLessThanOrEqual(32);
      const bounds = (await notification.boundingBox())!;
      expect(bounds.y).toBeGreaterThanOrEqual(0);
      expect(bounds.y).toBeLessThanOrEqual(32);
      expect(
        page.viewportSize()!.width - bounds.x - bounds.width,
      ).toBeLessThanOrEqual(32);
      await notification
        .getByRole("link", { name: "View details" })
        .press("Enter");
      await expect(page).toHaveURL(`${path}?step=set-utterances`);
      await expect(notification).toHaveCount(0);
      await expect(
        page.getByRole("button", { name: "Check collisions", exact: true }),
      ).toBeEnabled();
      await expect(
        page.getByRole("textbox", { name: "Add utterances" }),
      ).toBeEditable();
      expect(state.unexpected).toEqual([]);
    });
  }

  test("warns on browser Back but permits same-agent history navigation", async ({
    page,
  }) => {
    let finish!: (status: number) => void;
    const gate = new Promise<number>((resolve) => {
      finish = resolve;
    });
    await mockApi(page, true, gate);
    const path = `/coworker-skills/${skillId}/edit`;
    await page.goto(path);
    await expect(
      page.getByRole("textbox", { name: "Coworker skill name" }),
    ).toBeVisible();
    // Exercise the existing guard's native-history path independently of Next's route restoration.
    // Back to a real list entry still bypasses the warning; this does not cover that limitation.
    await page.evaluate((editPath) => {
      window.history.replaceState(window.history.state, "", "/coworker-skills");
      window.history.pushState(null, "", editPath);
    }, path);
    await expect(page).toHaveURL(path);
    await page
      .getByRole("button", { name: "Set utterances", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Check collisions", exact: true })
      .click();
    await expect(
      page.getByText(/Checking utterance collisions - this may take/),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Review and submit", exact: true })
      .click();
    await page.goBack();
    await expect(page).toHaveURL(`${path}?step=set-utterances`);
    await page.goBack();
    await expect(page).toHaveURL(path);
    await expect(
      page.getByRole("dialog", { name: "Leave collision check?" }),
    ).not.toBeVisible();
    await page.goBack();
    await expect(
      page.getByRole("dialog", { name: "Leave collision check?" }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Stay here", exact: true }).click();
    await expect(page).toHaveURL(path);
    await page.getByRole("link", { name: "Back to Coworker skills" }).click();
    await page.getByRole("button", { name: "Leave", exact: true }).click();
    await expect(page).toHaveURL("/coworker-skills");
    finish(200);
    await expect(readyToast(page)).not.toBeVisible();
  });

  test("warns on refresh only while checking", async ({ page }) => {
    let finish!: (status: number) => void;
    const gate = new Promise<number>((resolve) => {
      finish = resolve;
    });
    await mockApi(page, true, gate);
    await page.goto(`/coworker-skills/${skillId}/edit?step=set-utterances`);
    await page
      .getByRole("button", { name: "Check collisions", exact: true })
      .click();
    await expect(
      page.getByText(/Checking utterance collisions - this may take/),
    ).toBeVisible();
    const cdp = await page.context().newCDPSession(page);
    const unload = page.waitForEvent("dialog");
    await cdp.send("Page.reload");
    const dialog = await unload;
    expect(dialog.type()).toBe("beforeunload");
    await dialog.dismiss();
    finish(200);
    await expect(readyToast(page)).toContainText(readyMessage);
    const dialogs: string[] = [];
    page.on("dialog", async (event) => {
      dialogs.push(event.type());
      await event.dismiss();
    });
    await page.reload();
    await expect(
      page.getByRole("button", { name: "Check collisions", exact: true }),
    ).toBeEnabled();
    expect(dialogs).toEqual([]);
  });

  for (const width of [1440, 390]) {
    test(`completion toast fits at the top right and preserves the draft at ${width}px`, async ({
      page,
    }, testInfo) => {
      await page.setViewportSize({ width, height: 900 });
      await mockApi(page);
      const path = `/coworker-skills/${skillId}/edit`;
      await page.goto(`${path}?step=set-utterances&keep=yes`);
      await page
        .getByRole("textbox", { name: "Add utterances" })
        .fill("New unsaved request");
      await page.getByRole("button", { name: "Add", exact: true }).click();
      await page
        .getByRole("button", { name: "Check collisions", exact: true })
        .click();
      const notification = page
        .getByRole("status")
        .filter({ has: page.getByRole("link", { name: "View details" }) });
      await expect(notification).toContainText(readyMessage);
      await expect
        .poll(async () => (await notification.boundingBox())?.y ?? Infinity)
        .toBeLessThanOrEqual(32);
      const bounds = (await notification.boundingBox())!;
      expect(bounds.x).toBeGreaterThanOrEqual(0);
      expect(bounds.x + bounds.width).toBeLessThanOrEqual(width);
      expect(bounds.y).toBeLessThanOrEqual(32);
      expect(
        await notification.evaluate(
          (node) => node.scrollWidth <= node.clientWidth + 1,
        ),
      ).toBe(true);
      await page.screenshot({
        path: testInfo.outputPath("collision-ready-toast.png"),
      });
      await page
        .getByRole("button", { name: "Review and submit", exact: true })
        .click();
      await expect(
        notification.getByRole("link", { name: "View details" }),
      ).toHaveAttribute("href", `${path}?step=set-utterances&keep=yes`);
      await notification.getByRole("link", { name: "View details" }).click();
      await expect(page).toHaveURL(`${path}?step=set-utterances&keep=yes`);
      await expect(
        page.getByText("New unsaved request", { exact: true }),
      ).toBeVisible();
      await page
        .getByRole("button", { name: "Check collisions", exact: true })
        .click();
      await expect(notification).toHaveCount(1);
      await notification
        .getByRole("button", { name: "Close", exact: true })
        .click();
      await expect(notification).toHaveCount(0);
    });
  }
});

async function assertPaginationFits(pagination: Locator) {
  await pagination.scrollIntoViewIfNeeded();
  const bounds = await pagination.boundingBox();
  expect(bounds).not.toBeNull();
  const children = await pagination.locator(":scope > div").all();
  for (const child of children) {
    const rect = await child.boundingBox();
    expect(rect!.x).toBeGreaterThanOrEqual(bounds!.x - 1);
    expect(rect!.x + rect!.width).toBeLessThanOrEqual(
      bounds!.x + bounds!.width + 1,
    );
  }
  expect(
    await pagination.evaluate(
      (node) => node.scrollWidth <= node.clientWidth + 1,
    ),
  ).toBe(true);
}

for (const width of [1280, 390]) {
  test(`AI generation remains enabled for an incomplete edit draft at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const state = await mockApi(page, true, undefined, {
      ...skill,
      category_id: null,
      system_prompt_name: null,
      utterances: [],
    });
    let finish!: () => void;
    const gate = new Promise<void>((resolve) => {
      finish = resolve;
    });
    await page.route(
      "**/api/studio/skills/generate-utterances",
      async (route) => {
        expect(route.request().postDataJSON()).toEqual({
          skill_name: skill.skill_name,
          skill_description: skill.skill_description,
          existing_utterances: [],
        });
        await gate;
        await route.fulfill({
          json: { utterances: ["AI-generated IT request"] },
        });
      },
    );
    await openStep(page, "review");
    await page
      .getByRole("button", { name: "Set utterances", exact: true })
      .click();
    await expect(
      page.getByRole("button", { name: "Save as draft", exact: true }),
    ).toBeDisabled();
    const generate = page.getByRole("link", { name: "Generate with AI" });
    await expect(generate).toBeVisible();
    await generate.press("Enter");
    await expect(
      page.getByRole("status", { name: "Generating utterances..." }),
    ).toBeVisible();
    finish();
    await expect(
      page.getByText("AI-generated IT request", { exact: true }),
    ).toBeVisible();
    await expect(generate).toBeVisible();
    await page.screenshot({
      path: `/tmp/edit-ai-generation-${width}.png`,
      fullPage: true,
    });
    expect(state.unexpected).toEqual([]);
  });

  test(`draft requirements flag review steps and recover at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const state = await mockApi(page, true, undefined, {
      ...skill,
      skill_description: "",
      utterances: skill.utterances!.slice(0, 9),
    });
    await openStep(page, "review");
    const save = page.getByRole("button", {
      name: "Save as draft",
      exact: true,
    });
    const profile = page.getByRole("button", {
      name: "Add coworker skill profile",
      exact: true,
    });
    const utterances = page.getByRole("button", {
      name: "Set utterances",
      exact: true,
    });
    await expect(save).toBeDisabled();
    await expect(profile).toHaveAttribute("aria-invalid", "true");
    await expect(utterances).toHaveAttribute(
      "data-workflow-step-status",
      "danger",
    );
    for (const name of ["Choose MCP tools", "Choose data collections"]) {
      await expect(
        page.getByRole("button", { name, exact: true }),
      ).not.toHaveAttribute("aria-invalid", "true");
    }
    await profile.click();
    await page
      .getByRole("textbox", { name: "Description", exact: true })
      .fill("Help employees");
    await expect(profile).not.toHaveAttribute("aria-invalid", "true");
    await expect(save).toBeDisabled();
    await utterances.click();
    await expect(
      page.getByRole("alert").filter({ hasText: "Add at least 10 utterances" }),
    ).toBeVisible();
    await page
      .getByRole("textbox", { name: "Add utterances" })
      .fill("New tenth request");
    await page.getByRole("button", { name: "Add", exact: true }).click();
    await expect(save).toBeEnabled();
    await expect(utterances).not.toHaveAttribute("aria-invalid", "true");
    await page
      .getByRole("button", { name: "Review and submit", exact: true })
      .click();
    await expect(
      page.getByText(
        "Complete the highlighted steps before saving this draft.",
      ),
    ).toHaveCount(0);
    await expect(save).toBeEnabled();
    await utterances.click();
    const row = page
      .getByRole("row")
      .filter({ has: page.getByText("New tenth request", { exact: true }) });
    await row.getByRole("button", { name: "Delete", exact: true }).click();
    await expect(save).toBeDisabled();
    await expect(utterances).toHaveAttribute("aria-invalid", "true");
    expect(state.saveState.requests).toHaveLength(0);
    expect(state.unexpected).toEqual([]);
    await page.screenshot({
      path: `/tmp/edit-draft-validation-${width}.png`,
      fullPage: true,
    });
  });
}

test("saves from each edit step in place with a toast and retryable errors", async ({
  page,
}) => {
  const state = await mockApi(page);
  await openStep(page, "profile");
  const save = page.getByRole("button", { name: "Save as draft", exact: true });
  const success = page
    .getByRole("status")
    .filter({ hasText: 'Draft saved for "IT support".' });
  for (const step of [
    "Add coworker skill profile",
    "Set utterances",
    "Choose MCP tools",
    "Choose data collections",
    "Define ownership",
  ]) {
    await page.getByRole("button", { name: step, exact: true }).click();
    const url = page.url();
    await save.click();
    await expect(success).toBeVisible();
    await expect(page).toHaveURL(url);
    await expect(save).toBeEnabled();
    await expect
      .poll(async () => {
        const bounds = await success.boundingBox();
        return Math.max(
          bounds!.y,
          page.viewportSize()!.width - bounds!.x - bounds!.width,
        );
      })
      .toBeLessThan(50);
    await success.getByRole("button", { name: /close/i }).click();
  }
  expect(state.saveState.requests).toHaveLength(5);
  state.saveState.status = 500;
  await save.click();
  const error = page
    .getByRole("alert")
    .filter({ hasText: "Could not save the draft." });
  await expect(error).toContainText("Draft save failed");
  await expect(page).toHaveURL(/step=add-user/);
  state.saveState.status = 200;
  await save.click();
  await expect(success).toBeVisible();
  await expect(error).toHaveCount(0);
  await page
    .getByRole("button", { name: "Review and submit", exact: true })
    .click();
  await expect(save).toBeEnabled();
  await expect(
    page.getByRole("button", { name: "Submit coworker skill" }),
  ).toBeDisabled();
  expect(state.unexpected).toEqual([]);
});

test("blocks unfinished utterance saves and uses persisted IDs after saving in place", async ({
  page,
}) => {
  const state = await mockApi(page);
  await page.addInitScript(() =>
    sessionStorage.setItem("studio:utterances:skip-edit-warning", "true"),
  );
  await openStep(page);
  const save = page.getByRole("button", { name: "Save as draft", exact: true });
  const input = page.getByRole("textbox", { name: "Add utterances" });
  await input.fill("New saved request");
  await expect(save).toBeDisabled();
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(save).toBeEnabled();
  let finish!: () => void;
  state.saveState.wait = new Promise<void>((resolve) => {
    finish = resolve;
  });
  await save.click();
  await expect(
    page.getByRole("status", { name: "Saving coworker skill..." }),
  ).toBeVisible();
  expect(state.saveState.requests).toHaveLength(1);
  finish();
  await expect(page.getByText('Draft saved for "IT support".')).toBeVisible();
  const row = page
    .getByRole("row")
    .filter({ has: page.getByText("New saved request", { exact: true }) });
  await row.getByRole("button", { name: "Edit", exact: true }).click();
  await expect(save).toBeDisabled();
  const editor = page.getByRole("textbox", { name: "Edit New saved request" });
  await editor.fill("Updated saved request");
  const patch = page.waitForRequest((request) => request.method() === "PATCH");
  await editor.press("Enter");
  expect((await patch).url()).toContain(
    "/utterances/00000000-0000-4000-8000-000000000100",
  );
  await expect(
    page.getByText("Updated saved request", { exact: true }),
  ).toBeVisible();
  await expect(save).toBeEnabled();
  expect(state.unexpected).toEqual([]);
});

test("associates last-modified metadata after PATCH, failures, adding rows, search, pagination and review", async ({
  page,
}) => {
  const state = await mockApi(page);
  await page.addInitScript(() =>
    sessionStorage.setItem("studio:utterances:skip-edit-warning", "true"),
  );
  const originalModified = formatDate("2026-03-05T14:30:00Z", "");
  const newModified = formatDate(state.updateState.updatedAt, "");
  await openStep(page);
  const row = page
    .getByRole("row")
    .filter({ has: page.getByText("IT request 1", { exact: true }) });
  await expect(row.getByText("editor.1@okta.com")).toHaveCount(0);
  await expect(row.getByText("creator.1@okta.com")).toHaveCount(0);
  await row.getByRole("button", { name: "Edit", exact: true }).click();
  await expect(row.getByText("creator.1@okta.com")).toHaveCount(0);
  await page
    .getByRole("textbox", { name: "Edit IT request 1" })
    .fill("Updated IT request");
  state.updateState.status = 500;
  await page.getByRole("textbox", { name: "Edit IT request 1" }).press("Enter");
  await expect(
    page
      .getByRole("alert")
      .filter({ hasText: "Unable to update this utterance" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  state.updateState.status = 200;
  await row.getByRole("button", { name: "Edit", exact: true }).click();
  await page
    .getByRole("textbox", { name: "Edit IT request 1" })
    .fill("Updated IT request");
  await page.getByRole("textbox", { name: "Edit IT request 1" }).press("Enter");
  const updatedRow = page
    .getByRole("row")
    .filter({ has: page.getByText("Updated IT request", { exact: true }) });
  const identifier = updatedRow.getByText(newModified, {
    exact: true,
  });
  await expect(identifier).toBeVisible();
  await expect(updatedRow.getByText("creator.1@okta.com")).toHaveCount(0);
  await identifier.hover();
  await expect(page.getByRole("tooltip")).toContainText(newModified);
  await expect(page.getByRole("tooltip")).toHaveAttribute(
    "data-popper-placement",
    /bottom/,
  );
  await page
    .getByRole("textbox", { name: "Add utterances" })
    .fill("Unsaved manual request");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(
    page
      .getByRole("row")
      .filter({ hasText: "Unsaved manual request" })
      .getByRole("cell")
      .nth(3),
  ).toHaveText("-");
  await page
    .getByRole("navigation", { name: "Pagination" })
    .getByRole("button", { name: /next/i })
    .click();
  await expect(
    page.getByRole("row").filter({ hasText: "IT request 6" }),
  ).toContainText(originalModified);
  await page.getByRole("searchbox").fill("Updated IT request");
  await expect(identifier).toBeVisible();
  await page
    .getByRole("button", { name: "Review and submit", exact: true })
    .click();
  const review = page.getByRole("table", { name: "Utterances (13)" });
  await expect(review.getByRole("columnheader")).toHaveText([
    "",
    "Utterances",
    "Last modified on",
    "Collision",
  ]);
  await expect(
    review.getByRole("row").filter({ hasText: "Updated IT request" }),
  ).toContainText(newModified);
  await expect(
    review.getByRole("row").filter({ hasText: "Updated IT request" }),
  ).not.toContainText("creator.1@okta.com");
  await expect(
    review.getByRole("row").filter({ hasText: "Unsaved manual request" }),
  ).not.toContainText("e2e@okta.com");
  expect(state.unexpected).toEqual([]);
});

test("confirms saved ID deletion, preserves the draft after refetch, and skips confirmation for unsaved rows", async ({
  page,
}) => {
  const state = await mockApi(page);
  await openStep(page);
  const row = page
    .getByRole("row")
    .filter({ has: page.getByText("IT request 1", { exact: true }) });
  await expect(row).toBeVisible();
  await page
    .getByRole("navigation", { name: "Pagination" })
    .getByRole("button", { name: /next/i })
    .click();
  await expect(page.getByText("IT request 6", { exact: true })).toBeVisible();
  await page
    .getByRole("textbox", { name: "Add utterances" })
    .fill("Unsaved request");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(
    page
      .getByRole("table", { name: "Utterances (13)" })
      .getByRole("row")
      .nth(1),
  ).toContainText("Unsaved request");
  await expect(row).toBeVisible();
  await page
    .getByRole("button", { name: "Check collisions", exact: true })
    .click();
  await expect(row.getByText(/High: 90%/)).toBeVisible();
  await row
    .getByRole("button", { name: "Expand utterance conflicts" })
    .press("Enter");
  const collisions = page.getByRole("table", { name: "Collision details" });
  await expect(
    collisions.getByRole("columnheader", { name: "Owners" }),
  ).toBeVisible();
  await expect(
    collisions.getByRole("link", { name: /Other agent/ }),
  ).toHaveAttribute("target", "_blank");
  await expect(
    collisions.getByRole("link", { name: /Other agent/ }),
  ).toHaveAttribute("href", "/coworker-skills/other-agent");
  await row
    .getByRole("button", { name: "Collapse utterance conflicts" })
    .press("Enter");
  await row.getByRole("button", { name: "Delete", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Delete utterance?" });
  await expect(
    dialog.getByText(
      "The utterance and its collision details will be removed. Saved utterances are deleted immediately; unsaved utterances are removed from this draft.",
    ),
  ).toBeVisible();
  await expect(
    dialog.getByText(
      "Run another collision check before submitting for review.",
    ),
  ).toBeVisible();
  await dialog
    .getByRole("button", { name: "Delete utterance", exact: true })
    .click();
  await expect(
    page.getByRole("region", { name: "Utterance removed successfully." }),
  ).toBeFocused();
  await expect(row).toHaveCount(0);
  expect(state.deletions).toEqual([skill.utterances![0].utterance_id]);

  await page.getByRole("searchbox").fill("Unsaved request");
  const unsavedRow = page
    .getByRole("row")
    .filter({ hasText: "Unsaved request" });
  await unsavedRow.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(unsavedRow).toHaveCount(0);
  expect(state.deletions).toHaveLength(1);
  expect(state.unexpected).toEqual([]);
});

for (const width of [1280, 390]) {
  test(`select-all disables row editing and deletion at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const state = await mockApi(page);
    await openStep(page);
    const row = page.getByRole("row").filter({
      has: page.getByText("IT request 1", { exact: true }),
    });
    const selectAll = page.getByRole("checkbox", { name: /select all/i });
    await selectAll.focus();
    await selectAll.press("Space");
    await expect(selectAll).toBeChecked();
    for (const button of await page
      .getByRole("button", { name: /^(Edit|Delete)$/ })
      .all()) {
      await expect(button).toBeDisabled();
    }
    await row.getByText("IT request 1", { exact: true }).dblclick();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(row.getByRole("textbox")).toHaveCount(0);

    await page
      .getByRole("button", { name: "Delete selected utterances" })
      .click();
    const confirmation = page.getByRole("dialog");
    await expect(
      confirmation.getByText(
        "5 utterances have been selected and their collision details will be removed. Saved utterances are deleted immediately; unsaved utterances are removed from this draft.",
      ),
    ).toBeVisible();
    await confirmation
      .getByRole("button", { name: "Cancel", exact: true })
      .click();
    await expect(confirmation).toHaveCount(0);
    await row.getByRole("checkbox").uncheck();
    await expect(
      row.getByRole("button", { name: "Edit", exact: true }),
    ).toBeEnabled();
    await expect(
      row.getByRole("button", { name: "Delete", exact: true }),
    ).toBeEnabled();
    await selectAll.check();
    await selectAll.uncheck();
    await row.getByRole("button", { name: "Edit", exact: true }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    expect(state.deletions).toEqual([]);
    expect(state.bulkDeletions).toEqual([]);
    expect(state.unexpected).toEqual([]);
  });
}

for (const partialFailure of [false, true]) {
  test(`batches large utterance selections and reconciles results (partial failure: ${partialFailure})`, async ({
    page,
  }) => {
    test.setTimeout(90_000);
    const count = partialFailure ? 502 : 501;
    const initialSkill: SkillResponse = {
      ...skill,
      utterances: Array.from({ length: count }, (_, index) => ({
        utterance_id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, "0")}`,
        utterance_text: `Bulk request ${index + 1}`,
      })),
    };
    const state = await mockApi(page, true, undefined, initialSkill);
    let finish!: () => void;
    state.batchState.waitAt = 2;
    state.batchState.wait = new Promise<void>((resolve) => {
      finish = resolve;
    });
    if (partialFailure) state.batchState.failAt = 2;
    await openStep(page);
    const pagination = page.getByRole("navigation", { name: "Pagination" });
    const pageSize = pagination.getByRole("spinbutton", {
      name: "Rows per page",
    });
    await pageSize.fill("100");
    await pageSize.press("Enter");
    for (let pageIndex = 0; pageIndex < Math.ceil(count / 100); pageIndex++) {
      if (pageIndex)
        await pagination.getByRole("button", { name: /next/i }).click();
      await page.getByRole("checkbox", { name: /select all/i }).check();
    }
    await page
      .getByRole("button", { name: "Delete selected utterances" })
      .click();
    await page
      .getByRole("dialog")
      .getByRole("button", { name: `Delete ${count} utterances` })
      .click();
    await expect.poll(() => state.bulkDeletions.length).toBe(2);
    await expect(
      page.getByRole("status", { name: "Deleting utterances..." }),
    ).toBeVisible();
    expect(state.bulkDeletions.map((batch) => batch.length)).toEqual([
      500,
      count - 500,
    ]);
    expect(state.saved.utterances).toHaveLength(count - 500);
    finish();
    if (partialFailure) {
      const message =
        "Removed 500 utterances, but deletion is incomplete. Please retry the remaining selection.";
      await expect(page.getByRole("region", { name: message })).toBeFocused();
      await expect(
        page.getByRole("table", { name: "Utterances (2)" }),
      ).toBeVisible();
      await expect(
        page.getByRole("checkbox", { name: /select all/i }),
      ).toBeChecked();
      await page
        .getByRole("button", { name: "Delete selected utterances" })
        .click();
      await page
        .getByRole("dialog")
        .getByRole("button", { name: "Delete 2 utterances" })
        .click();
      await expect(
        page.getByRole("region", {
          name: "2 utterances removed successfully.",
        }),
      ).toBeFocused();
      expect(state.bulkDeletions[2]).toEqual(state.bulkDeletions[1]);
    } else {
      await expect(
        page.getByRole("region", {
          name: `${count} utterances removed successfully.`,
        }),
      ).toBeFocused();
    }
    expect(state.saved.utterances).toEqual([]);
    expect(state.deletions).toEqual([]);
    expect(state.unexpected).toEqual([]);
  });
}

test("deletes a selection across pages with one bulk request and keeps it deleted after refetch", async ({
  page,
}) => {
  const state = await mockApi(page);
  await openStep(page);
  await page.getByRole("checkbox", { name: /select all/i }).check();
  const pagination = page.getByRole("navigation", { name: "Pagination" });
  await pagination.getByRole("button", { name: /next/i }).click();
  await page.getByRole("checkbox", { name: /select all/i }).check();
  await pagination.getByRole("button", { name: /next/i }).click();
  await page.getByRole("checkbox", { name: /select all/i }).check();
  await page
    .getByRole("button", { name: "Delete selected utterances" })
    .click();
  const dialog = page.getByRole("dialog");
  const dialogCopy = dialog.getByText(
    "12 utterances have been selected and their collision details will be removed. Saved utterances are deleted immediately; unsaved utterances are removed from this draft.",
  );
  await expect(dialogCopy).toBeVisible();
  await expect(dialogCopy).toHaveCSS("color", "rgb(110, 110, 110)");
  await dialog.getByRole("button", { name: "Delete 12 utterances" }).click();
  await expect(
    page.getByRole("region", { name: "12 utterances removed successfully." }),
  ).toBeFocused();
  expect(state.bulkDeletions).toEqual([
    skill.utterances!.map((row) => row.utterance_id),
  ]);
  expect(state.deletions).toEqual([]);
  await page.reload();
  await expect(
    page.getByRole("textbox", { name: "Add utterances" }),
  ).toBeVisible();
  await expect(page.getByText("IT request 1", { exact: true })).toHaveCount(0);
  expect(state.unexpected).toEqual([]);
});

for (const width of [1440, 390]) {
  test(`truncates long utterances with a bottom tooltip in edit and review at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 1000 });
    const state = await mockApi(page);
    await openStep(page);
    const utterance =
      "A long employee question about account permissions and access to internal services. "
        .repeat(4)
        .trim();
    await page.getByRole("textbox", { name: "Add utterances" }).fill(utterance);
    await page.getByRole("button", { name: "Add", exact: true }).click();
    for (const step of ["utterances", "review"]) {
      if (step === "review") {
        await page
          .getByRole("button", { name: "Review and submit", exact: true })
          .click();
      }
      const table = page.getByRole("table", { name: "Utterances (13)" });
      const text = table.getByText(utterance, { exact: true });
      await text.scrollIntoViewIfNeeded();
      await expect(text).toHaveCSS("text-overflow", "ellipsis");
      await expect(text).toHaveCSS("white-space", "nowrap");
      await expect(text).toHaveCSS("overflow", "hidden");
      expect(
        await text.evaluate((node) => node.scrollWidth > node.clientWidth),
      ).toBe(true);
      const bounds = await text.boundingBox();
      expect(bounds!.height).toBeLessThan(40);
      await page.mouse.move(0, 0);
      await page.keyboard.press("Tab");
      await text.focus();
      await expect(page.getByRole("tooltip")).toHaveText(utterance);
      await expect(page.getByRole("tooltip")).toHaveAttribute(
        "data-popper-placement",
        /bottom/,
      );
      await page.screenshot({
        path: testInfo.outputPath(`${step}-long-utterance.png`),
      });
      await text.blur();
    }
    expect(state.unexpected).toEqual([]);
  });
}

for (const width of [1440, 390]) {
  test(`centers placeholder hyphens under their column headings at ${width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize({ width, height: 1000 });
    const state = await mockApi(page);
    await openStep(page);
    await page
      .getByRole("textbox", { name: "Add utterances" })
      .fill("Alignment request");
    await page.getByRole("button", { name: "Add", exact: true }).click();

    for (const step of ["utterances", "review"]) {
      if (step === "review") {
        await page
          .getByRole("button", { name: "Review and submit", exact: true })
          .click();
      }
      const table = page.getByRole("table", { name: "Utterances (13)" });
      const row = table
        .getByRole("row")
        .filter({ has: page.getByText("Alignment request", { exact: true }) });
      await expect(row).toBeVisible();
      await row.scrollIntoViewIfNeeded();
      const measurements = await table.evaluate((tableNode) => {
        const headers = Array.from(
          tableNode.querySelectorAll('th, [role="columnheader"]'),
        );
        const rowNode = Array.from(
          tableNode.querySelectorAll('tr, [role="row"]'),
        ).find((node) => node.textContent?.includes("Alignment request"))!;
        const cells = rowNode.querySelectorAll('td, [role="cell"]');
        const center = (node: Element) => {
          const rect = node.getBoundingClientRect();
          return rect.x + rect.width / 2;
        };
        const textCenter = (node: Element) => {
          const text = document
            .createTreeWalker(node, NodeFilter.SHOW_TEXT)
            .nextNode()!;
          const range = document.createRange();
          range.selectNodeContents(text);
          const rect = range.getBoundingClientRect();
          return rect.x + rect.width / 2;
        };
        return ["Last modified on", "Collision"].map((label) => {
          const index = headers.findIndex(
            (header) => header.textContent === label,
          );
          return {
            label,
            value: cells[index].textContent,
            cellCenter: center(cells[index]),
            hyphenCenter: textCenter(cells[index]),
            headerCenter: center(headers[index]),
            headingTextCenter: textCenter(headers[index]),
          };
        });
      });
      for (const measurement of measurements) {
        expect(measurement.value).toBe("-");
        expect(
          Math.abs(measurement.hyphenCenter - measurement.cellCenter),
        ).toBeLessThan(1);
        expect(
          Math.abs(measurement.hyphenCenter - measurement.headerCenter),
        ).toBeLessThan(1);
        expect(
          Math.abs(measurement.hyphenCenter - measurement.headingTextCenter),
        ).toBeLessThan(1);
      }
      await page.screenshot({
        path: testInfo.outputPath(`${step}-hyphens.png`),
      });
    }
    expect(state.unexpected).toEqual([]);
  });
}

for (const viewport of [
  { width: 1440, height: 1000 },
  { width: 768, height: 1024 },
  { width: 390, height: 844 },
]) {
  test(`pagination and review hierarchy at ${viewport.width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize(viewport);
    const state = await mockApi(page);
    await openStep(page);
    const pagination = page.getByRole("navigation", { name: "Pagination" });
    await expect(pagination).toBeVisible();
    await assertPaginationFits(pagination);
    await page.screenshot({ path: testInfo.outputPath("utterances.png") });
    await pagination.getByRole("button", { name: /next/i }).click();
    await expect(page.getByText("IT request 6", { exact: true })).toBeVisible();
    await page.getByRole("searchbox").fill("IT request 1");
    await expect(page.getByText("IT request 1", { exact: true })).toBeVisible();

    await openStep(page, "review");
    const mainHeading = page.getByRole("heading", {
      name: "Review and submit",
      level: 4,
    });
    await expect(mainHeading).toBeVisible();
    const mainSize = await mainHeading.evaluate((node) =>
      parseFloat(getComputedStyle(node).fontSize),
    );
    for (const name of [
      "Coworker skill details",
      "Utterances (12)",
      "MCP tools",
      "Data collections",
      "Ownership",
    ]) {
      const heading = page.getByRole("heading", {
        name,
        exact: true,
        level: 5,
      });
      expect(
        await heading.evaluate((node) =>
          parseFloat(getComputedStyle(node).fontSize),
        ),
      ).toBeLessThan(mainSize);
    }
    const reviewTable = page.getByRole("table", { name: "Utterances (12)" });
    await expect(
      reviewTable.getByRole("button", { name: /edit|delete/i }),
    ).toHaveCount(0);
    await assertPaginationFits(pagination);
    await page.screenshot({ path: testInfo.outputPath("review.png") });
    await page
      .getByRole("button", { name: "Edit utterances", exact: true })
      .click();
    await expect(page).toHaveURL(/step=set-utterances/);
    expect(state.unexpected).toEqual([]);
  });
}

for (const viewport of [
  { width: 1440, height: 1000 },
  { width: 390, height: 844 },
]) {
  test(`name availability status is compact with a spinner at ${viewport.width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize(viewport);
    const state = await mockApi(page);
    let finish!: () => void;
    const pending = new Promise<void>((resolve) => {
      finish = resolve;
    });
    await page.route("**/api/studio/skills/name-exists?*", async (route) => {
      expect(route.request().method()).toBe("HEAD");
      expect(
        new URL(route.request().url()).searchParams.get("exclude_skill_id"),
      ).toBe(skillId);
      await pending;
      await route.fulfill({ status: 404, body: "" });
    });
    await openStep(page, "profile");
    const name = page.getByRole("textbox", {
      name: "Coworker skill name",
      exact: true,
    });
    await name.fill("New support agent");
    const status = page
      .getByRole("status")
      .filter({ hasText: "Checking coworker skill name availability..." });
    try {
      await expect(status).toBeVisible();
      await expect(name).toHaveAttribute(
        "aria-describedby",
        (await status.getAttribute("id")) as string,
      );
      await status.scrollIntoViewIfNeeded();
      const spinner = status.locator('[role="progressbar"]');
      await expect(spinner).toBeVisible();
      const inputBounds = (await name.boundingBox())!;
      const statusBounds = (await status.boundingBox())!;
      const gap = statusBounds.y - inputBounds.y - inputBounds.height;
      expect(gap).toBeGreaterThanOrEqual(0);
      expect(gap).toBeLessThanOrEqual(8);
      const spinnerWidth = await spinner.evaluate((node) =>
        parseFloat(getComputedStyle(node).width),
      );
      expect(spinnerWidth).toBeGreaterThan(0);
      expect(spinnerWidth).toBeLessThanOrEqual(16);
      expect(
        await status.evaluate(
          (node) => node.scrollWidth <= node.clientWidth + 1,
        ),
      ).toBe(true);
      await page.screenshot({
        path: testInfo.outputPath("name-availability.png"),
      });
    } finally {
      finish();
    }
    await expect(status).toHaveCount(0);
    expect(state.unexpected).toEqual([]);
  });
  test(`duplicate utterances stay in the input with an inline error at ${viewport.width}px`, async ({
    page,
  }, testInfo) => {
    await page.setViewportSize(viewport);
    const state = await mockApi(page);
    await openStep(page);
    const input = page.getByRole("textbox", { name: "Add utterances" });
    await input.fill("IT request 1\nNew IT request\nnew it request");
    await page.getByRole("button", { name: "Add", exact: true }).click();
    await expect(input).toHaveValue("IT request 1\nnew it request");
    await expect(input).toHaveAttribute("aria-invalid", "true");
    await expect(input).toBeFocused();
    const error = page
      .getByRole("alert")
      .filter({ hasText: "2 utterances already exist." });
    await expect(error).toBeVisible();
    await expect(input).toHaveAttribute(
      "aria-describedby",
      (await error.getAttribute("id")) as string,
    );
    const firstRow = page
      .getByRole("table", { name: "Utterances (13)" })
      .getByRole("row")
      .nth(1);
    await expect(firstRow).toContainText("New IT request");
    await error.scrollIntoViewIfNeeded();
    const inputBounds = (await input.boundingBox())!;
    const errorBounds = (await error.boundingBox())!;
    expect(errorBounds.y).toBeGreaterThanOrEqual(
      inputBounds.y + inputBounds.height,
    );
    expect(Math.abs(errorBounds.x - inputBounds.x)).toBeLessThanOrEqual(1);
    expect(
      await error.evaluate((node) => node.scrollWidth <= node.clientWidth + 1),
    ).toBe(true);
    await page.screenshot({
      path: testInfo.outputPath("duplicate-utterances.png"),
    });
    await input.fill("More specific IT request");
    await expect(error).toHaveCount(0);
    await input.press("Control+Enter");
    await expect(input).toHaveValue("");
    await expect(
      page
        .getByRole("table", { name: "Utterances (14)" })
        .getByRole("row")
        .nth(1),
    ).toContainText("More specific IT request");
    expect(state.unexpected).toEqual([]);
  });
}

test("blocks editing without ownership", async ({ page }) => {
  await mockApi(page, false);
  await openStep(page);
  await expect(page.getByRole("alert")).toBeVisible();
  await expect(
    page.getByRole("textbox", { name: "Add utterances" }),
  ).toHaveCount(0);
});

test("reuses collection data when moving between utterances and review", async ({
  page,
}) => {
  const state = await mockApi(page);
  await openStep(page);
  await expect(
    page.getByRole("table", { name: "Utterances (12)" }),
  ).toBeVisible();
  await expect.poll(() => new Set(state.collectionRequests).size).toBe(3);
  const initialRequests = [...state.collectionRequests];
  await page
    .getByRole("button", { name: "Review and submit", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Review and submit", level: 4 }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Edit utterances", exact: true })
    .click();
  await expect(
    page.getByRole("textbox", { name: "Add utterances" }),
  ).toBeVisible();
  expect(state.collectionRequests).toEqual(initialRequests);
  expect(state.unexpected).toEqual([]);
});

test("long utterance input is capped and resets after Add", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 600 });
  await mockApi(page);
  await openStep(page);

  const input = page.getByRole("textbox", { name: "Add utterances" });
  const add = page.getByRole("button", { name: "Add", exact: true });
  await input.fill(
    Array.from({ length: 100 }, (_, index) => `New request ${index + 1}`).join(
      "\n",
    ),
  );
  const expandedSize = await input.evaluate((element) => ({
    clientHeight: element.clientHeight,
    scrollHeight: element.scrollHeight,
  }));
  expect(expandedSize.clientHeight).toBeLessThanOrEqual(200);
  expect(expandedSize.scrollHeight).toBeGreaterThan(expandedSize.clientHeight);
  await expect(add).toBeInViewport();

  await add.click();
  await expect(input).toHaveValue("");
  await expect
    .poll(() => input.evaluate((element) => element.clientHeight))
    .toBeLessThanOrEqual(80);
});
