import { expect, test, type Page } from "@playwright/test";
import { config } from "dotenv";
import { encode } from "next-auth/jwt";
import { readFile } from "node:fs/promises";
import axe from "axe-core";

config({ path: ".env.local" });
const datasetId = "question-results-dataset";
const sessionId = "question-results-session";
const path = `/datasets/${datasetId}/experiments/${sessionId}`;
async function selectFilter(page: Page, label: string, option: string) {
  await page.getByRole("button", { name: "Filters", exact: true }).click();
  await page.getByRole("menuitem", { name: new RegExp(`^${label}`) }).click();
  if (option === "Legacy Sales") {
    await expect(
      page.getByRole("radio", { name: option, exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: "/tmp/question-results-filter-menu.png",
      fullPage: true,
      animations: "disabled",
    });
  }
  await page.getByRole("radio", { name: option, exact: true }).check();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
}
const rows = Array.from({ length: 512 }, (_, index) => ({
  run_id: `run-${index}`,
  question: `Question ${String(index).padStart(3, "0")}`,
  expected_skill: index % 2 ? "HR" : "Support",
  routed_skills: index % 3 ? [index % 2 ? "HR" : "Support"] : ["Sales"],
  match: index % 3 !== 0,
  correctness_score: index === 510 ? 0 : 0.9,
  hallucination_score: index === 509 ? 0.8 : 1,
  unsupported_claim_count: index % 3 ? 0 : 2,
  agent_answer: `Answer ${index}`,
  correctness_reason:
    index === 510 ? "Entitlement was incorrect" : "Correct policy",
  hallucination_reason: index === 509 ? "Unsupported grounding" : "Grounded",
}));

test.beforeEach(async ({ context, baseURL }) => {
  test.skip(
    !baseURL || !["localhost", "127.0.0.1"].includes(new URL(baseURL).hostname),
    "Local server only",
  );
  const secret = process.env.NEXTAUTH_SECRET;
  test.skip(!secret, "Requires local authentication configuration");
  const name = "authjs.session-token";
  await context.addCookies([
    {
      name,
      value: await encode({
        secret: secret!,
        salt: name,
        token: {
          sub: "eval-test",
          email: "eval@example.com",
          name: "Eval Tester",
          accessTokenExpires: Date.now() + 3600000,
        },
      }),
      url: baseURL!,
      httpOnly: true,
      sameSite: "Lax",
    },
  ]);
  await context.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    let json: unknown = {};
    if (url.pathname === "/api/auth/session")
      json = {
        user: {
          id: "eval-test",
          email: "eval@example.com",
          name: "Eval Tester",
        },
        expires: "2099-01-01T00:00:00Z",
      };
    if (url.pathname === "/api/rbac/access")
      json = { isSuperAdmin: true, email: "eval@example.com", ownership: {} };
    if (url.pathname === "/api/studio/eval/datasets")
      json = [
        { id: datasetId, name: "Support golden dataset", example_count: 512 },
      ];
    if (url.pathname.endsWith(`/${datasetId}/experiments`))
      json = [
        {
          id: sessionId,
          name: "Question results validation",
          status: "completed",
          total: 512,
          skill_names: ["HR", "Support", "Sales"],
        },
      ];
    if (url.pathname.endsWith(`/${sessionId}/results`))
      json = {
        total_runs: 512,
        routing_pool: ["HR", "Support", "Sales"],
        metrics: {
          routing_accuracy: 0.66,
          correctness: 0.9,
          hallucination: 0.99,
        },
      };
    if (url.pathname.endsWith(`/${sessionId}/detailed-results`)) {
      const offset = Number(url.searchParams.get("offset") || 0);
      json = {
        session_id: sessionId,
        total_runs: rows.length,
        runs: rows.slice(offset, offset + 500),
      };
    }
    await route.fulfill({ json });
  });
});

test("legacy actual agent remains selectable when routed skills is empty", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.route(
    "**/api/studio/eval/experiments/*/detailed-results?*",
    (route) =>
      route.fulfill({
        json: {
          session_id: sessionId,
          total_runs: 1,
          runs: [
            { ...rows[0], routed_skills: [], routed_skill: "Legacy Sales" },
          ],
        },
      }),
  );
  await page.goto(path, { waitUntil: "domcontentloaded" });
  await page
    .getByRole("tab", { name: "Question results", exact: true })
    .click();
  await selectFilter(page, "Actual coworker skill", "Legacy Sales");
  const table = page
    .getByRole("region", { name: "Question results", exact: true })
    .getByRole("table");
  await expect(
    table.getByRole("button", { name: "Question 000", exact: true }),
  ).toBeVisible();
  await expect(table.getByText("Legacy Sales", { exact: false })).toBeVisible();
  await table.scrollIntoViewIfNeeded();
  await page.screenshot({
    path: "/tmp/question-results-legacy-agent.png",
    fullPage: true,
  });
});

test("question results fetch all pages, search reasoning, combine filters, sort and export the view", async ({
  page,
}) => {
  const offsets: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname.endsWith("/detailed-results"))
      offsets.push(url.searchParams.get("offset") || "0");
  });
  await page.setViewportSize({ width: 1800, height: 1000 });
  await page.goto(path, { waitUntil: "domcontentloaded" });
  await page
    .getByRole("tab", { name: "Question results", exact: true })
    .click();
  const table = page
    .getByRole("region", { name: "Question results", exact: true })
    .getByRole("table");
  await expect(table).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Question results (512)" }),
  ).toBeVisible();
  expect(offsets).toContain("500");
  const loadedOffsets = [...offsets];
  await expect(
    table.getByRole("columnheader", { name: /^Claims/ }),
  ).toBeVisible();
  const search = page.getByRole("searchbox", { name: "Search keywords" });
  await search.fill("entitlement");
  await expect(
    table.getByRole("button", { name: "Question 510", exact: true }),
  ).toBeVisible();
  await expect(
    table.getByText("Correctness below 80%", { exact: false }),
  ).toBeVisible();
  await search.fill("unsupported grounding");
  await expect(
    table.getByRole("button", { name: "Question 509", exact: true }),
  ).toBeVisible();
  await expect(
    table.getByText("Hallucination at or above 20%", { exact: false }),
  ).toBeVisible();
  await search.fill("");
  await selectFilter(page, "Expected coworker skill", "Support");
  await selectFilter(page, "Actual coworker skill", "Sales");
  await selectFilter(page, "Routing outcome", "Misrouted");
  await selectFilter(page, "Failure mode", "Unsupported claims");
  await expect(
    table.getByRole("button", { name: "Question 000", exact: true }),
  ).toBeVisible();
  await table.getByRole("columnheader", { name: /^Question/ }).click();
  await table.getByRole("columnheader", { name: /^Question/ }).click();
  await expect(
    table.getByRole("columnheader", { name: /^Question/ }),
  ).toHaveAttribute("aria-sort", "descending");
  await expect(table.getByRole("row").nth(1)).toContainText("Question 510");
  await page.getByRole("button", { name: "Next page", exact: true }).click();
  await expect(table.getByRole("row").nth(1)).toContainText("Question 450");
  await expect(
    page.getByText("Expected coworker skill: Support", { exact: true }),
  ).toBeVisible();
  const download = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download results", exact: true })
    .click();
  const csv = await readFile((await (await download).path())!, "utf8");
  expect(csv.split("\r\n")).toHaveLength(87);
  expect(csv.split("\r\n")[1]).toContain("Question 510");
  expect(csv).not.toContain("Question 509");
  await page.screenshot({
    path: "/tmp/question-results-desktop.png",
    fullPage: true,
  });
  expect(offsets).toEqual(loadedOffsets);
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () => {
    const { axe } = window as unknown as { axe: typeof import("axe-core") };
    return (
      await axe.run(
        document.querySelector('section[aria-label="Question results"]')!
          .parentElement!,
      )
    ).violations.map((v) => ({ id: v.id, nodes: v.nodes.map((n) => n.html) }));
  });
  // Odyssey 1.67.0 renders removable filter tags as li[role=button].
  // Record this upstream issue without allowing unrelated accessibility failures.
  const unexpected = violations.filter(
    (violation) =>
      !(
        (violation.id === "aria-allowed-role" &&
          violation.nodes.every(
            (html) => html.startsWith("<li ") && html.includes('role="button"'),
          )) ||
        (violation.id === "list" &&
          violation.nodes.every(
            (html) =>
              html.startsWith("<ul ") &&
              html.includes('aria-label="Active filters"'),
          ))
      ),
  );
  if (violations.length) {
    test.info().annotations.push({
      type: "upstream-accessibility",
      description:
        "Odyssey 1.67.0 active filter tags have invalid list/button semantics.",
    });
    await test.info().attach("odyssey-filter-accessibility", {
      body: JSON.stringify(violations),
      contentType: "application/json",
    });
  }
  expect(unexpected).toEqual([]);
  await page
    .getByRole("button", { name: "Clear filters", exact: true })
    .click();
  await expect(
    page.getByRole("spinbutton", { name: "Page", exact: true }),
  ).toHaveValue("1");
  for (const [name, question] of [
    [/^Correctness/, "Question 510"],
    [/^Hallucination/, "Question 509"],
  ] as const) {
    const column = table.getByRole("columnheader", { name });
    await column.click();
    const wanted = name.source.includes("Correctness")
      ? "ascending"
      : "descending";
    if ((await column.getAttribute("aria-sort")) !== wanted)
      await column.click();
    await expect(column).toHaveAttribute("aria-sort", wanted);
    await expect(table.getByRole("row").nth(1)).toContainText(question);
  }
  const claims = table.getByRole("columnheader", { name: /^Claims/ });
  await claims.click();
  await expect(claims).toHaveAttribute("aria-sort", /ascending|descending/);
  await search.fill("not a matching question");
  await expect(
    page.getByRole("heading", { name: "No matching questions." }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Download results", exact: true }),
  ).toBeDisabled();
});

test("diagnostic drill-down shares editable filters and the drawer remains keyboard accessible", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1024, height: 650 });
  await page.goto(path, { waitUntil: "domcontentloaded" });
  await page
    .getByRole("button", {
      name: "View 256 questions for Support",
      exact: true,
    })
    .click();
  await expect(
    page.getByText("Expected coworker skill: Support", { exact: true }),
  ).toBeVisible();
  await selectFilter(page, "Expected coworker skill", "HR");
  const question = page.getByRole("button", {
    name: "Question 001",
    exact: true,
  });
  await question.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("dialog", { name: "Question detail" }),
  ).toContainText("Answer 1");
  await page.keyboard.press("Escape");
  await expect(question).toBeFocused();
  await page
    .getByText("Expected coworker skill: HR", { exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({
    path: "/tmp/question-results-short.png",
    fullPage: true,
  });
  await page
    .getByRole("tab", { name: "Eval diagnostics", exact: true })
    .click();
  await page
    .getByRole("tab", { name: "Question results", exact: true })
    .click();
  await expect(
    page.getByText("Expected coworker skill: HR", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Close navigation", exact: true })
    .click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page
    .getByText("Expected coworker skill: HR", { exact: true })
    .scrollIntoViewIfNeeded();
  await page.screenshot({
    path: "/tmp/question-results-mobile.png",
    fullPage: true,
  });
});

test("filter chips are keyboard-removable and empty results recover without losing other filters", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.goto(path, { waitUntil: "domcontentloaded" });
  await page
    .getByRole("tab", { name: "Question results", exact: true })
    .click();
  const filterButton = page.getByRole("button", {
    name: "Filters",
    exact: true,
  });
  await filterButton.focus();
  await page.keyboard.press("Enter");
  const expected = page.getByRole("menuitem", {
    name: /^Expected coworker skill/,
  });
  await expected.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("radio", { name: "Support", exact: true }).focus();
  await page.keyboard.press("Space");
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await expect(filterButton).toBeFocused();
  await selectFilter(page, "Actual coworker skill", "Sales");
  const search = page.getByRole("searchbox", { name: "Search keywords" });
  await search.fill("no-such-question-unique");
  await expect(
    page.getByText("No matching questions.", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Download results", exact: true }),
  ).toHaveAttribute("aria-disabled", "true");
  await expect(filterButton).toBeEnabled();
  await search.fill("");
  await expect(
    page.getByRole("button", { name: "Question 000", exact: true }),
  ).toBeVisible();
  const chip = page.getByRole("button", {
    name: /^Expected coworker skill: Support/,
  });
  await chip.focus();
  await page.keyboard.press("Backspace");
  await expect(chip).toHaveCount(0);
  await expect(
    page.getByText("Actual coworker skill: Sales", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Question 003", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Clear filters", exact: true })
    .click();
  await expect(
    page.getByText("Actual coworker skill: Sales", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Question 001", exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: "/tmp/question-results-filters-cleared.png",
    fullPage: true,
    animations: "disabled",
  });
});

test("a failed later result page shows Retry without offering a partial export", async ({
  page,
}) => {
  let fails = true;
  await page.route(
    "**/api/studio/eval/experiments/*/detailed-results?*",
    async (route) => {
      const offset = Number(
        new URL(route.request().url()).searchParams.get("offset") || 0,
      );
      if (offset > 0 && fails)
        await route.fulfill({ status: 403, json: { detail: "Unavailable" } });
      else
        await route.fulfill({
          json: {
            session_id: sessionId,
            total_runs: rows.length,
            runs: rows.slice(offset, offset + 500),
          },
        });
    },
  );
  await page.goto(path, { waitUntil: "domcontentloaded" });
  await page
    .getByRole("tab", { name: "Question results", exact: true })
    .click();
  const alert = page
    .getByRole("alert")
    .filter({ hasText: "Unable to load question results." });
  await expect(alert).toBeVisible({ timeout: 15000 });
  await expect(
    page.getByRole("button", { name: "Download results", exact: true }),
  ).toHaveCount(0);
  fails = false;
  await alert.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Question results (512)" }),
  ).toBeVisible();
});
