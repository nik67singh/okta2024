import { expect, test } from "@playwright/test";
import { config } from "dotenv";
import { encode } from "next-auth/jwt";
import { readFile } from "node:fs/promises";
import axe from "axe-core";

config({ path: ".env.local" });

test("dataset picker centers an accessible spinner while datasets load", async ({
  page,
}) => {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/studio/eval/datasets?**", async (route) => {
    await pending;
    await route.fulfill({ json: [] });
  });
  await page.goto("/datasets/experiments/new");
  await page
    .getByRole("button", { name: "Select dataset", exact: true })
    .click();
  const drawer = page.getByRole("dialog", {
    name: "Select dataset",
    exact: true,
  });
  const status = drawer.getByRole("status");
  await expect(status).toHaveText("Loading datasets");
  await expect(status).toHaveCSS("align-items", "center");
  await expect(status).toHaveCSS("justify-content", "center");
  await expect(
    drawer.getByRole("progressbar", { includeHidden: true }),
  ).toBeVisible();
  await expect(drawer.getByRole("progressbar")).toHaveCount(0);
  const header = await drawer.locator("header").boundingBox();
  const footer = await drawer.locator("footer").boundingBox();
  const loading = await status.boundingBox();
  expect(header && footer && loading).toBeTruthy();
  expect(
    Math.abs(
      loading!.y +
        loading!.height / 2 -
        (header!.y + header!.height + footer!.y) / 2,
    ),
  ).toBeLessThan(2);
  await page.screenshot({
    path: "/tmp/dataset-picker-loading.png",
    animations: "disabled",
  });
  release();
  await expect(status).toHaveCount(0);
});

test("create experiment stays accessible at a 200 percent zoom-equivalent viewport and denies non-owners", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.route("**/api/rbac/access", (route) =>
    route.fulfill({
      json: { isSuperAdmin: false, email: "eval@example.com", ownership: {} },
    }),
  );
  await page.goto("/datasets/experiments/new");
  await expect(
    page.getByRole("button", { name: "Start the experiment" }),
  ).toBeDisabled();
  await expect(page.getByRole("status")).toContainText("owner");
  // Browser zoom halves the CSS viewport; CSS zoom alone does not resize vh units.
  await page.setViewportSize({ width: 720, height: 450 });
  await expect(
    page.getByRole("link", { name: "Cancel", exact: true }),
  ).toBeInViewport();
  await page
    .getByRole("button", { name: "Select dataset" })
    .scrollIntoViewIfNeeded();
  await page.screenshot({
    path: "/tmp/experiment-zoom.png",
    animations: "disabled",
  });
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () =>
    (
      await (window as unknown as { axe: typeof import("axe-core") }).axe.run(
        document.querySelector("section[aria-labelledby]")!,
      )
    ).violations.map((v) => v.id),
  );
  expect(violations).toEqual([]);
});

test("all-active mode disables manual selection and starts against the fixed dataset", async ({
  page,
}) => {
  test.setTimeout(60000);
  await page.setViewportSize({ width: 1280, height: 650 });
  await page.route("**/api/studio/skills", (route) =>
    route.fulfill({
      json: [
        {
          skill_id: "agent",
          skill_name: "Support agent",
          status: "active",
          created_at: "2026-09-25",
          updated_at: "2026-09-25",
        },
      ],
    }),
  );
  let finish!: () => void;
  const release = new Promise<void>((resolve) => {
    finish = resolve;
  });
  const requests: unknown[] = [];
  await page.route("**/api/studio/eval/run-routing", async (route) => {
    requests.push(route.request().postDataJSON());
    await release;
    await route.fulfill({ json: { eval_id: "new-run", status: "running" } });
  });
  let statusRequests = 0;
  let runStatus = "running";
  await page.route(
    "**/api/studio/eval/datasets/support/experiments?**",
    (route) => route.fulfill({ json: [] }),
  );
  await page.route("**/api/studio/eval/status/new-run", (route) => {
    statusRequests += 1;
    return route.fulfill({
      json: {
        eval_id: "new-run",
        status: runStatus,
        completed: 2,
        total: 10,
        permissions: { canCancel: false },
      },
    });
  });
  await page.goto("/datasets/experiments/new?datasetId=support");
  await expect(
    page.getByRole("textbox", { name: "Dataset", exact: true }),
  ).toHaveValue("Sample support dataset");
  await expect(
    page.getByRole("button", { name: "Update dataset" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Select coworker skills" }).click();
  const drawer = page.getByRole("dialog", {
    name: "Select coworker skills to test",
  });
  const all = drawer.getByRole("checkbox", {
    name: "Test against all active coworker skills in Okta One",
  });
  await all.focus();
  await page.keyboard.press("Space");
  for (const box of await drawer.getByRole("table").getByRole("checkbox").all())
    await expect(box).toBeDisabled();
  await page.screenshot({
    path: "/tmp/experiment-all-active.png",
    animations: "disabled",
  });
  await drawer
    .getByRole("button", { name: "Use selected coworker skills" })
    .click();
  await page.getByRole("combobox", { name: "Evaluation metrics" }).click();
  await page
    .getByRole("option", {
      name: "Routing accuracy, answer correctness, and hallucination",
    })
    .click();
  const start = page.getByRole("button", { name: "Start the experiment" });
  await expect(start).toBeEnabled();
  await page.screenshot({
    path: "/tmp/experiment-ready-short.png",
    animations: "disabled",
  });
  await start.click();
  await expect(page.getByRole("status")).toContainText(
    "Starting the experiment",
  );
  await expect.poll(() => requests.length).toBe(1);
  expect(requests[0]).toEqual({
    dataset_id: "support",
    eval_type: "routing_quality",
    all_active: true,
    skill_ids: [],
  });
  finish();
  await expect(page).toHaveURL(
    /\/eval-new\/dataset-experiments\/support\/experiments$/,
    {
      timeout: 20000,
    },
  );
  await expect(
    page.getByRole("heading", { name: "Sample support dataset", exact: true }),
  ).toBeVisible();
  await expect.poll(() => statusRequests).toBeGreaterThan(0);
  expect(
    await page.evaluate(() => localStorage.getItem("studio.eval.activeEvalId")),
  ).toBe(JSON.stringify({ datasetId: "support", evalId: "new-run" }));
  const beforeReload = statusRequests;
  await page.reload();
  await expect.poll(() => statusRequests).toBeGreaterThan(beforeReload);
  await expect(
    page.getByRole("heading", { name: "Sample support dataset", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => localStorage.getItem("studio.eval.activeEvalId")),
  ).toBe(JSON.stringify({ datasetId: "support", evalId: "new-run" }));
  await page.screenshot({ path: "/tmp/experiment-running-details.png" });
  await page.addScriptTag({ content: axe.source });
  expect(
    await page.evaluate(async () =>
      (
        await window.axe.run(
          document.querySelector("section[aria-labelledby]")!,
        )
      ).violations.map((violation) => violation.id),
    ),
  ).toEqual([]);
  runStatus = "completed";
  await expect(page.getByRole("status")).toContainText(
    "Run completed for Sample support dataset.",
    {
      timeout: 12000,
    },
  );
  expect(
    await page.evaluate(() => localStorage.getItem("studio.eval.activeEvalId")),
  ).toBeNull();
  const terminalRequests = statusRequests;
  await page.waitForTimeout(5500);
  expect(statusRequests).toBe(terminalRequests);
  expect(requests).toHaveLength(1);
});

for (const status of ["failed", "cancelled"]) {
  test(`run details retains storage on request failure and clears on ${status}`, async ({
    page,
  }) => {
    let failRequest = true;
    await page.route("**/api/studio/eval/status/stored-run", (route) =>
      route.fulfill(
        failRequest
          ? { status: 503, json: { detail: "Unavailable" } }
          : {
              json: { eval_id: "stored-run", status, completed: 2, total: 10 },
            },
      ),
    );
    await page.goto("/datasets/experiments/new");
    await page.evaluate(() =>
      localStorage.setItem(
        "studio.eval.activeEvalId",
        JSON.stringify({ datasetId: "support", evalId: "stored-run" }),
      ),
    );
    await page.goto("/eval-new/experiments/stored-run?datasetId=support");
    await expect(
      page.getByRole("button", { name: "Retry", exact: true }),
    ).toBeVisible({ timeout: 20000 });
    expect(
      await page.evaluate(() =>
        localStorage.getItem("studio.eval.activeEvalId"),
      ),
    ).toBe(JSON.stringify({ datasetId: "support", evalId: "stored-run" }));
    failRequest = false;
    const retry = page.getByRole("button", { name: "Retry", exact: true });
    await retry.focus();
    await page.keyboard.press("Enter");
    await expect
      .poll(() =>
        page.evaluate(() => localStorage.getItem("studio.eval.activeEvalId")),
      )
      .toBeNull();
    await expect(
      page
        .getByRole("region", { name: "Experiment details", exact: true })
        .getByRole(status === "failed" ? "alert" : "status"),
    ).toContainText(
      status === "failed" ? "Experiment failed." : "Experiment cancelled.",
    );
  });
}

test("agent picker selects across pages, restores focus and commits tags", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.route("**/api/studio/skills", (route) =>
    route.fulfill({
      json: Array.from({ length: 12 }, (_, index) => ({
        skill_id: `agent-${index}`,
        skill_name: `Agent ${index}`,
        skill_description: "Support",
        status: index % 2 ? "active" : "draft",
        category_name: "Legal",
        created_at: "2026-09-25",
        updated_at: "2026-09-25",
      })),
    }),
  );
  await page.goto("/datasets/experiments/new");
  const trigger = page.getByRole("button", {
    name: "Select coworker skills",
    exact: true,
  });
  await trigger.click();
  const drawer = page.getByRole("dialog", {
    name: "Select coworker skills to test",
  });
  const confirm = drawer.getByRole("button", {
    name: "Use selected coworker skills",
  });
  await expect(confirm).toBeDisabled();
  const checkbox = drawer
    .getByRole("row")
    .filter({ has: page.getByRole("link", { name: /^Agent 0\b/ }) })
    .getByRole("checkbox");
  await checkbox.focus();
  await page.keyboard.press("Space");
  await expect(confirm).toBeEnabled();
  const search = drawer.getByRole("searchbox", { name: /Search/ });
  await search.fill("Agent 11");
  await drawer
    .getByRole("row")
    .filter({ has: page.getByRole("link", { name: /^Agent 11\b/ }) })
    .getByRole("checkbox")
    .check();
  await expect(
    drawer.getByRole("region", { name: "Selected coworker skills (2)" }),
  ).toBeVisible();
  await search.clear();
  await expect(checkbox).toBeChecked();
  await drawer.getByRole("button", { name: "Next page", exact: true }).click();
  await expect(
    drawer
      .getByRole("row")
      .filter({ has: page.getByRole("link", { name: /^Agent 11\b/ }) })
      .getByRole("checkbox"),
  ).toBeChecked();
  await drawer
    .getByRole("button", { name: "Previous page", exact: true })
    .click();
  await page.addScriptTag({ content: axe.source });
  const violations = await drawer.evaluate(async (element) =>
    (
      await (window as unknown as { axe: typeof import("axe-core") }).axe.run(
        element,
      )
    ).violations.map(({ id }) => id),
  );
  expect(violations).toEqual([]);
  await page.screenshot({
    path: "/tmp/agent-picker-selected.png",
    animations: "disabled",
  });
  await confirm.click();
  await expect(drawer).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Update coworker skills", exact: true }),
  ).toBeFocused();
  await expect(
    page.getByRole("combobox", { name: "Coworker skills to test" }),
  ).toContainText("Agent 11");
  await page
    .getByRole("button", { name: "Update coworker skills", exact: true })
    .click();
  await expect(
    drawer.getByRole("region", { name: "Selected coworker skills (2)" }),
  ).toBeVisible();
  await drawer
    .getByRole("button", { name: "Agent 0 Remove tag", exact: true })
    .focus();
  await page.keyboard.press("Backspace");
  await expect(
    drawer.getByRole("region", { name: "Selected coworker skills (1)" }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Update coworker skills", exact: true }),
  ).toBeFocused();
  await page
    .getByRole("button", { name: "Update coworker skills", exact: true })
    .click();
  await expect(
    drawer.getByRole("region", { name: "Selected coworker skills (2)" }),
  ).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 600 });
  await expect(confirm).toBeInViewport();
  await page.screenshot({
    path: "/tmp/agent-picker-short.png",
    animations: "disabled",
  });
});

test("agent picker loads only on opening and recovers from lookup failure", async ({
  page,
}) => {
  let requests = 0;
  let fail = true;
  await page.route("**/api/studio/skills", async (route) => {
    requests++;
    await route.fulfill(
      fail ? { status: 500, json: { detail: "Unavailable" } } : { json: [] },
    );
  });
  await page.goto("/datasets/experiments/new");
  expect(requests).toBe(0);
  await page
    .getByRole("button", { name: "Select coworker skills", exact: true })
    .click();
  const drawer = page.getByRole("dialog", {
    name: "Select coworker skills to test",
  });
  await expect(
    drawer.getByText("Unable to load coworker skills. Please try again."),
  ).toBeVisible({ timeout: 15000 });
  await expect(
    drawer.getByRole("button", { name: "Use selected coworker skills" }),
  ).toBeDisabled();
  fail = false;
  await drawer.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(
    drawer.getByText("Unable to load coworker skills. Please try again."),
  ).toHaveCount(0);
  await expect(
    drawer.getByRole("button", { name: "Use selected coworker skills" }),
  ).toBeDisabled();
});

test("detail preview supports named tabs, keyboard navigation and accessible panels", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.goto("/datasets/template-preview/experiment?filter=mine");
  await expect(page).toHaveURL(/\/eval-diagnostics\?filter=mine$/);
  const mainTabs = page.getByRole("tablist", { name: "Experiment details" });
  const heading = page.getByRole("heading", {
    name: "routing-eval-6skills-1786638601",
    level: 1,
  });
  await expect(heading).toBeVisible();
  await expect(page.getByRole("button", { name: "Rerun" })).toBeDisabled();
  await expect(
    page.getByRole("button", { name: "Export", exact: true }),
  ).toBeDisabled();
  await page.addScriptTag({ content: axe.source });
  const violations = await page.evaluate(async () => {
    const { axe } = window as unknown as { axe: typeof import("axe-core") };
    const result = await axe.run(
      document.querySelector("section[aria-labelledby]")!,
    );
    return result.violations.map(({ id, description }) => ({
      id,
      description,
    }));
  });
  expect(violations).toEqual([]);
  await page.screenshot({
    path: "/tmp/detail-preview-desktop.png",
    animations: "disabled",
    fullPage: true,
  });
  await mainTabs.getByRole("tab", { name: "Eval diagnostics" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(
    mainTabs.getByRole("tab", { name: "Question results" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/question-results\?filter=mine$/);
  await expect(
    page.getByRole("tabpanel", { name: "Question results" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    mainTabs.getByRole("tab", { name: "Question results" }),
  ).toHaveAttribute("aria-selected", "true");
  await page.goBack();
  await expect(
    mainTabs.getByRole("tab", { name: "Eval diagnostics" }),
  ).toHaveAttribute("aria-selected", "true");
  await page.getByRole("link", { name: "View details" }).click();
  await expect(
    page.getByRole("tabpanel", { name: "Failure modes" }),
  ).toBeVisible();
  await expect(page).toHaveURL(/\/eval-diagnostics\?filter=mine$/);
  await page.goForward();
  await expect(
    mainTabs.getByRole("tab", { name: "Question results" }),
  ).toHaveAttribute("aria-selected", "true");
  await page.goto("/datasets/template-preview/experiment/unknown");
  await expect(
    page.getByRole("heading", { name: "404", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("tablist", { name: "Experiment details" }),
  ).toHaveCount(0);
});

test("detail preview keeps header and tabs visible on short screens", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1024, height: 600 });
  await page.goto("/datasets/template-preview/experiment/eval-diagnostics");
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toBeVisible();
  const before = await heading.boundingBox();
  await page.getByRole("table", { name: "Coworker skill performance" }).hover();
  await page.mouse.wheel(0, 900);
  await expect(
    page.getByRole("tablist", { name: "Experiment details" }),
  ).toBeInViewport();
  expect((await heading.boundingBox())!.y).toBeCloseTo(before!.y, 0);
  await heading.evaluate((element) => {
    element.textContent = "LongExperimentName".repeat(8);
  });
  const bounds = await heading.boundingBox();
  expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(1024);
  await expect(page.getByRole("button", { name: "Rerun" })).toBeInViewport();
  await page.screenshot({
    path: "/tmp/detail-preview-short.png",
    animations: "disabled",
    fullPage: true,
  });
});

test("new experiment footer remains at the bottom while the form scrolls", async ({
  page,
}) => {
  for (const height of [1000, 600]) {
    await page.setViewportSize({ width: 1440, height });
    await page.goto("/datasets/experiments/new");
    const start = page.getByRole("button", { name: "Start the experiment" });
    await expect(start).toBeVisible();
    const before = await start.boundingBox();
    expect(before).not.toBeNull();
    expect(height - (before!.y + before!.height)).toBeCloseTo(32, 0);
    await page.getByRole("textbox", { name: /Description/ }).hover();
    await page.mouse.wheel(0, 800);
    await expect(start).toBeInViewport();
    const after = await start.boundingBox();
    expect(after!.y).toBeCloseTo(before!.y, 0);
    await page.screenshot({
      path: `/tmp/new-experiment-footer-${height}.png`,
      fullPage: true,
      animations: "disabled",
    });
  }
});

test("new experiment styling and evaluation methods remain UI-only and accessible", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  const evalRequests: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/studio/eval/"))
      evalRequests.push(request.url());
  });
  await page.goto("/datasets/experiments/new");
  const metrics = page.getByRole("combobox", { name: "Evaluation metrics" });
  await expect(metrics).toBeEnabled();
  await expect(
    page.getByText(
      "Evaluate coworker skills with a fixed dataset in a routing environment.",
      { exact: true },
    ),
  ).toHaveCSS("color", "rgb(110, 110, 110)");
  await expect(
    page.getByText("Choose the coworker skills you want to test.", {
      exact: true,
    }),
  ).toHaveCSS("color", "rgb(110, 110, 110)");
  await expect(
    page.getByText(
      "Pass criteria per coworker skill: routing ≥ 80% · correctness ≥ 80% · hallucination < 20%",
      { exact: true },
    ),
  ).toHaveCSS("color", "rgb(110, 110, 110)");
  await page.screenshot({
    path: "/tmp/new-experiment-aligned.png",
    fullPage: true,
  });
  await metrics.focus();
  await expect(metrics).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("listbox")).toBeVisible();
  await page.screenshot({
    path: "/tmp/new-experiment-select-open.png",
    fullPage: true,
    animations: "disabled",
  });
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(metrics).toHaveText(
    "Routing accuracy, answer correctness, and hallucination",
  );
  await metrics.click();
  await page.getByRole("option", { name: "Human in the loop" }).click();
  await expect(metrics).toHaveAccessibleDescription(/followup_message/);
  await metrics.click();
  await expect(page.getByRole("option", { name: /Full Quality/ })).toHaveCount(
    0,
  );
  await page.keyboard.press("Escape");
  await expect(metrics).toBeFocused();
  await expect(
    page.getByRole("button", { name: "Start the experiment" }),
  ).toBeDisabled();
  expect(evalRequests).toEqual([]);
  await page.addScriptTag({ content: axe.source });
  expect(
    await page.evaluate(async () => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (
        await axe.run(document.querySelector("section[aria-labelledby]")!)
      ).violations.map((v) => ({
        id: v.id,
        nodes: v.nodes.map((node) => ({
          target: node.target,
          message: node.failureSummary,
        })),
      }));
    }),
  ).toEqual([]);
});

test("new experiment opens a standalone detail page and returns to datasets", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.goto("/datasets");
  await page
    .getByRole("button", { name: "New experiment", exact: true })
    .click();
  await expect(page).toHaveURL(/\/eval-new\/experiments\/new$/);
  await expect(
    page.getByRole("heading", { name: "New experiment", level: 3 }),
  ).toBeVisible();
  await expect(page.getByRole("tablist")).toHaveCount(0);
  await expect(
    page.getByRole("textbox", { name: /Description/ }),
  ).toBeDisabled();
  await expect(
    page.getByRole("button", { name: "Start the experiment" }),
  ).toBeDisabled();
  await page.screenshot({
    path: "/tmp/new-experiment-template.png",
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("link", { name: "Cancel", exact: true }).click();
  await expect(page).toHaveURL(/\/eval-new\/dataset-experiments$/);
  const row = page
    .getByRole("row")
    .filter({ hasText: "Sample support dataset" });
  await row
    .getByRole("button", { name: "New experiment for Sample support dataset" })
    .click();
  await expect(page).toHaveURL(/\/eval-new\/experiments\/new\?datasetId=/);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "New experiment", level: 3 }),
  ).toBeVisible();
  const back = page.getByRole("link", {
    name: "Back to datasets and experiments",
  });
  await back.focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/eval-new\/dataset-experiments$/);
});

test("dataset columns share equal widths except description", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.goto("/datasets");
  await expect(page.getByRole("columnheader").first()).toBeVisible();
  const widths = await page
    .getByRole("columnheader")
    .evaluateAll((headers) =>
      headers.slice(0, 6).map((header) => header.getBoundingClientRect().width),
    );
  expect(widths).toHaveLength(6);
  expect(widths[1]).toBeCloseTo(220, 0);
  for (const index of [2, 3, 4, 5]) {
    expect(Math.abs(widths[index] - widths[0])).toBeLessThanOrEqual(1);
  }
  await page.screenshot({
    path: "/tmp/dataset-equal-columns.png",
    fullPage: true,
    animations: "disabled",
  });
});

test("upload fields align at full width with the file area", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.goto("/datasets");
  await page
    .getByRole("button", { name: "Upload dataset", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Upload Golden Dataset" });
  await expect(
    dialog.getByText("Upload a CSV file to create a new dataset.", {
      exact: true,
    }),
  ).toHaveCSS("color", "rgb(110, 110, 110)");
  await expect(
    dialog.getByText("1 CSV file with up to 500 questions, maximum 10 MiB.", {
      exact: true,
    }),
  ).toHaveCSS("color", "rgb(110, 110, 110)");
  const fieldBounds = async (name: string) =>
    dialog.getByRole("textbox", { name, exact: false }).evaluate((element) => {
      const bounds = element
        .closest(".MuiInputBase-root")!
        .getBoundingClientRect();
      return { left: bounds.left, right: bounds.right };
    });
  const name = await fieldBounds("Dataset name");
  const description = await fieldBounds("Description");
  const picker = dialog.locator('input[type="file"]');
  const fileArea = await picker.evaluate((element) => {
    let parent = element.parentElement;
    while (parent && getComputedStyle(parent).borderTopStyle !== "dashed")
      parent = parent.parentElement;
    if (!parent) throw new Error("Missing file area");
    const bounds = parent.getBoundingClientRect();
    return { left: bounds.left, right: bounds.right };
  });
  for (const field of [name, description]) {
    expect(Math.abs(field.left - fileArea.left)).toBeLessThanOrEqual(2);
    expect(Math.abs(field.right - fileArea.right)).toBeLessThanOrEqual(2);
  }
  await page.screenshot({
    path: "/tmp/dataset-upload-full-width.png",
    animations: "disabled",
    fullPage: true,
  });
});

test("dataset description follows the name and exposes full text on focus", async ({
  page,
}) => {
  const description =
    "A long dataset description covering employee policies, support questions, and expected answers for the complete evaluation dataset.";
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({
      json: [
        {
          id: "description-test",
          name: "Description dataset",
          description,
          example_count: 5,
        },
      ],
    }),
  );
  await page.goto("/datasets");
  await expect(
    page.getByRole("columnheader", { name: /Dataset \/ Experiment/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("columnheader", { name: "Description", exact: true }),
  ).toHaveCount(0);
  const trigger = page
    .getByRole("cell")
    .filter({
      has: page.getByRole("link", { name: "Description dataset", exact: true }),
    })
    .getByText(description, { exact: true });
  await expect(trigger).toBeVisible();
  expect(
    await trigger.evaluate(
      (element) => element.scrollWidth > element.clientWidth,
    ),
  ).toBe(true);
  await page.keyboard.press("Tab");
  await trigger.focus();
  await expect(
    page.getByRole("tooltip", { name: description, exact: true }),
  ).toBeVisible();
});

test("datasets-only list fetches experiments only after opening dataset details", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  let experimentRequests = 0;
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.match(/datasets\/[^/]+\/experiments$/))
      experimentRequests++;
  });
  await page.goto("/datasets");
  await expect(
    page.getByRole("columnheader", { name: /Dataset/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Expand", exact: true }),
  ).toHaveCount(2);
  await expect(
    page.getByRole("button", { name: "New experiment", exact: true }),
  ).toBeEnabled();
  await expect(
    page.getByRole("link", {
      name: "New experiment for Sample support dataset",
      exact: true,
    }),
  ).toBeEnabled();
  await expect(
    page.getByRole("link", {
      name: "New experiment for Sample HR dataset",
      exact: true,
    }),
  ).toBeEnabled();
  await page.screenshot({ path: "/tmp/datasets-only.png", fullPage: true });
  expect(experimentRequests).toBe(0);
  await page
    .getByRole("link", { name: "Sample support dataset", exact: true })
    .click();
  await expect(page).toHaveURL(/datasets\/support\/experiments$/);
  await expect(
    page.getByRole("heading", { name: "Sample support dataset" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Experiments", exact: true }),
  ).toHaveCount(0);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Sample support dataset" }),
  ).toBeVisible();
  expect(experimentRequests).toBeGreaterThan(0);
  await page
    .getByRole("link", { name: "Back to Dataset & Experiments" })
    .click();
  await expect(page).toHaveURL(/\/datasets$/);
});

const datasets = [
  {
    id: "support",
    name: "Sample support dataset",
    example_count: 500,
    experiment_count: 5,
    uploaded_by: "Alex Morgan",
  },
  {
    id: "hr",
    name: "Sample HR dataset",
    example_count: 120,
    experiment_count: 2,
    uploaded_by: "Sam Lee",
  },
];

test.beforeEach(async ({ context, baseURL }) => {
  test.skip(
    !baseURL || !["localhost", "127.0.0.1"].includes(new URL(baseURL).hostname),
    "Local server only",
  );
  const secret = process.env.NEXTAUTH_SECRET;
  test.skip(!secret, "Requires the local auth secret");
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
    const path = new URL(route.request().url()).pathname;
    await route.fulfill({
      json:
        path === "/api/auth/session"
          ? {
              user: {
                id: "eval-test",
                name: "Eval Tester",
                email: "eval@example.com",
              },
              expires: "2099-01-01T00:00:00Z",
            }
          : path === "/api/rbac/access"
            ? { isSuperAdmin: true, email: "eval@example.com", ownership: {} }
            : path === "/api/studio/eval/datasets"
              ? datasets
              : path === "/api/fastapi/tools" ||
                  /\/datasets\/[^/]+\/experiments$/.test(path)
                ? []
                : {},
    });
  });
});

test("legacy query links redirect to standalone routes and unknown routes stay unavailable", async ({
  page,
}) => {
  await page.goto("/eval-new?tab=dataset-experiments&tracking=demo");
  await expect(page).toHaveURL(/\/datasets\?tracking=demo$/);
  await expect(page.getByRole("tablist")).toHaveCount(0);
  const response = await page.goto("/eval-new/not-a-tab");
  expect(response?.status()).toBe(404);
});

test("dataset sort tooltips use sentence-case labels without changing headings", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  await page.goto("/datasets");
  for (const [heading, label] of [
    ["Dataset / Experiment", "dataset"],
    ["Questions", "questions"],
    ["Experiments", "experiments"],
    ["Last run", "last run"],
    ["Run by", "run by"],
    ["Uploaded by", "uploaded by"],
    ["Uploaded on", "uploaded on"],
  ]) {
    const column = page.getByRole("columnheader").filter({ hasText: heading });
    await expect(column.getByText(heading, { exact: true })).toBeVisible();
    const control = column.getByRole("button");
    await control.hover();
    await expect(page.getByRole("tooltip")).toHaveText(
      new RegExp(`^Sort by ${label} (ascending|descending)$`),
    );
    const initialLabel = await control.getAttribute("aria-label");
    const firstDirection = initialLabel!.endsWith("descending")
      ? "descending"
      : "ascending";
    for (const direction of [
      firstDirection,
      firstDirection === "ascending" ? "descending" : "ascending",
    ]) {
      await control.focus();
      await control.press("Enter");
      await expect(control).toHaveAccessibleName(
        `Sorted by ${label} ${direction}`,
      );
      await expect(column).toHaveAttribute("aria-sort", direction);
      if (label === "questions") {
        await expect(
          page.getByRole("cell", { name: /^Sample .* dataset$/ }),
        ).toHaveText(
          direction === "ascending"
            ? ["Sample HR dataset", "Sample support dataset"]
            : ["Sample support dataset", "Sample HR dataset"],
        );
      }
    }
  }
});

test("dataset filters include the runner and current user", async ({
  page,
}) => {
  await page.route("**/api/studio/eval/datasets?**", (route) =>
    route.fulfill({
      json: [
        {
          id: "mine",
          name: "My evaluation dataset",
          example_count: 20,
          uploaded_by: "eval@example.com",
          last_run_by: "eval@example.com",
          active_run: { eval_id: "run-1" },
          experiments: [{ eval_id: "run-1", status: "running" }],
        },
        {
          id: "other",
          name: "Other evaluation dataset",
          example_count: 10,
          uploaded_by: "sam@okta.com",
          last_run_by: "sam@okta.com",
          experiments: [{ eval_id: "run-2", status: "error" }],
        },
        {
          id: "cancelled",
          name: "Escalation evaluation dataset",
          experiment_count: 16,
          active_run: null,
          experiments: [
            {
              eval_id: "run-3",
              status: "cancelled",
              metrics: { routing_accuracy: 0.0778 },
            },
            { eval_id: "run-4", status: "completed" },
          ],
        },
        {
          id: "test-ds",
          name: "Test dataset",
          example_count: 344,
          experiment_count: 0,
          active_run: null,
          experiments: [],
        },
      ],
    }),
  );
  await page.goto("/datasets");
  // A dataset has no status of its own (BTGAI-3771): no column, and no filter for it.
  await expect(page.getByRole("columnheader", { name: "Status" })).toHaveCount(
    0,
  );
  await page.getByRole("button", { name: "Filters", exact: true }).click();
  await expect(page.getByRole("menuitem", { name: /^Status/ })).toHaveCount(0);
  await expect(page.getByRole("menuitem", { name: /^Run by/ })).toBeVisible();
  await expect(
    page.getByRole("menuitem", { name: /^Uploaded by/ }),
  ).toBeVisible();
  await page.getByRole("menuitem", { name: /^Run by/ }).click();
  await expect(page.getByRole("radio", { name: "My runs" })).toBeVisible();
});

test("agent and dataset pickers filter owned items", async ({ page }) => {
  await page.route("**/api/rbac/access", (route) =>
    route.fulfill({
      json: {
        isSuperAdmin: true,
        email: "eval@example.com",
        ownership: { skill: ["mine-agent"] },
      },
    }),
  );
  await page.route("**/api/studio/skills**", (route) =>
    route.fulfill({
      json: [
        {
          skill_id: "mine-agent",
          skill_name: "My support agent",
          status: "active",
          category_name: "IT Support",
          created_at: "2026-09-01",
          updated_at: "2026-09-28",
        },
        {
          skill_id: "other-agent",
          skill_name: "Other legal agent",
          status: "draft",
          category_name: "Legal",
          created_at: "2026-09-01",
          updated_at: "2026-09-20",
        },
      ],
    }),
  );
  await page.route("**/api/studio/eval/datasets?**", (route) =>
    route.fulfill({
      json: [
        {
          id: "mine-dataset",
          name: "My dataset",
          example_count: 20,
          uploaded_by: "eval@example.com",
          updated_at: "2026-09-28",
        },
        {
          id: "other-dataset",
          name: "Other dataset",
          example_count: 10,
          uploaded_by: "sam@okta.com",
          updated_at: "2026-09-20",
        },
      ],
    }),
  );
  await page.goto("/datasets/experiments/new");
  await page
    .getByRole("button", { name: "Select coworker skills", exact: true })
    .click();
  const agents = page.getByRole("dialog", {
    name: "Select coworker skills to test",
  });
  await agents.getByRole("columnheader", { name: /Last edit time/ }).click();
  await expect(
    agents.getByRole("columnheader", { name: /Last edit time/ }),
  ).toHaveAttribute("aria-sort", /ascending|descending/);
  await agents.getByRole("button", { name: "Filters" }).click();
  await page.getByRole("menuitem", { name: /^Owner/ }).click();
  await page.getByRole("radio", { name: "My Coworker Skills" }).check();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await expect(
    agents.getByRole("link", { name: "My support agent" }),
  ).toBeVisible();
  await expect(
    agents.getByRole("link", { name: "Other legal agent" }),
  ).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page
    .getByRole("button", { name: "Select dataset", exact: true })
    .click();
  const dataset = page.getByRole("dialog", {
    name: "Select dataset",
    exact: true,
  });
  await dataset.getByRole("button", { name: "Filters" }).click();
  await page.getByRole("menuitem", { name: /^Uploaded by/ }).click();
  await page.getByRole("radio", { name: "My datasets" }).check();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await expect(
    dataset.getByRole("radio", { name: "Select dataset: My dataset" }),
  ).toBeVisible();
  await expect(
    dataset.getByRole("radio", { name: "Select dataset: Other dataset" }),
  ).toHaveCount(0);
});

for (const width of [1440, 1024]) {
  test(`eval tabs and sample search work at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/eval-new");
    await expect(page).toHaveURL(/\/play$/);
    await expect(
      page.getByRole("heading", { name: "Chat with coworker skills" }),
    ).toBeVisible();
    if (width === 1440) {
      const subtitle = page.getByText(
        "Chat with coworker skills in a routing environment or run eval to improve coworker skill quality",
        { exact: true },
      );
      const dimensions = await subtitle.evaluate((element) => ({
        height: element.getBoundingClientRect().height,
        lineHeight: parseFloat(getComputedStyle(element).lineHeight),
        right: element.getBoundingClientRect().right,
      }));
      expect(dimensions.height).toBeLessThanOrEqual(dimensions.lineHeight + 1);
      expect(dimensions.right).toBeLessThanOrEqual(width);
    }
    const play = page.getByRole("link", {
      name: "Chat with coworker skills",
      exact: true,
    });
    const datasets = page.getByRole("link", {
      name: "Dataset & experiments",
      exact: true,
    });
    await expect(page.getByRole("tablist")).toHaveCount(0);
    await expect(page.getByRole("table")).toHaveCount(0);
    await datasets.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/datasets$/);
    await page.reload();
    await expect(page).toHaveURL(/\/datasets$/);
    await page.goBack();
    await expect(page).toHaveURL(/\/play$/);
    await page.goForward();
    await expect(page).toHaveURL(/\/datasets$/);
    await expect(
      page.getByRole("cell", { name: "Sample support dataset", exact: true }),
    ).toBeVisible();
    const search = page.getByRole("searchbox", { name: /Search datasets/ });
    await search.fill("support");
    await expect(
      page.getByRole("cell", { name: "Sample HR dataset", exact: true }),
    ).toHaveCount(0);
    await search.clear();
    await expect(
      page.getByRole("cell", { name: "Sample HR dataset", exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: `/tmp/eval-new-${width}.png`,
      fullPage: true,
    });
    await play.click();
    await expect(page).toHaveURL(/\/play$/);
    await expect(page.getByRole("table")).toHaveCount(0);
    await expect(
      page.getByRole("heading", { name: "Chat with coworker skills" }),
    ).toBeVisible();
  });
}

test("keeps the Builder play chat borderless, white, and responsive", async ({
  page,
}) => {
  await page.route("**/api/studio/skills**", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.route("**/api/rbac/access", (route) =>
    route.fulfill({
      json: {
        isSuperAdmin: true,
        email: "eval@example.com",
        ownership: {},
        policies: { "chat:use": { allowed: true, filterByOwner: false } },
      },
    }),
  );
  await page.route("**/api/okta-one/auth/me", (route) =>
    route.fulfill({
      json: {
        user: {
          id: "eval-test",
          name: "Eval Tester",
          email: "eval@example.com",
        },
      },
    }),
  );
  await page.route("**/api/okta-one/langgraph/threads**", (route) =>
    route.fulfill({ json: { threads: [] } }),
  );

  await page.goto("/play");
  const chat = page.getByRole("region", { name: "Coworker skill chat" });
  await expect(chat).toBeVisible();
  await expect(chat).toHaveCSS("background-color", "rgb(255, 255, 255)");
  const chatFrame = page.locator('[data-se="listing-data-view-frame"]');
  await expect(chatFrame).toHaveCSS("background-color", "rgb(255, 255, 255)");
  await expect(chatFrame).toHaveCSS("border-top-width", "0px");
  await expect(chatFrame).toHaveCSS("border-right-width", "0px");
  await expect(chatFrame).toHaveCSS("border-bottom-width", "0px");
  await expect(chatFrame).toHaveCSS("border-left-width", "0px");
  await expect(chatFrame).toHaveCSS("border-radius", "0px");
  await expect(chatFrame).toHaveCSS("box-shadow", "none");
  await page.addScriptTag({ content: axe.source });

  for (const [width, height] of [
    [1920, 1080],
    [1440, 900],
    [1024, 768],
    [768, 844],
    [390, 844],
    [320, 700],
  ] as const) {
    await page.setViewportSize({ width, height });
    await expect(chat).toBeVisible();
    const frameBox = await chatFrame.boundingBox();
    expect(frameBox).not.toBeNull();
    if (width === 390) expect(frameBox!.width).toBeGreaterThanOrEqual(270);
    if (width === 320) expect(frameBox!.width).toBeGreaterThanOrEqual(200);
    if (width <= 768) {
      await expect(
        page.locator('[data-se="studio-side-nav-rail"]'),
      ).toBeVisible();
    }
    if (width <= 390) {
      const title = chat.getByRole("heading", {
        name: "Select a coworker skill",
      });
      const connected = chat.getByText("Connected to Dex");
      await expect(title).toBeVisible();
      await expect(connected).toBeVisible();
      const titleBox = await title.boundingBox();
      const connectedBox = await connected.boundingBox();
      expect(titleBox && connectedBox).toBeTruthy();
      expect(connectedBox!.y).toBeGreaterThan(titleBox!.y + titleBox!.height);
    }
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    if (width === 390) {
      const violations = await chat.evaluate(async (element) =>
        (
          await (
            window as unknown as { axe: typeof import("axe-core") }
          ).axe.run(element)
        ).violations.map((violation) => violation.id),
      );
      expect(violations).toEqual([]);
    }
    await page.screenshot({
      path: `/tmp/builder-play-responsive-${width}.png`,
    });
  }
});

test("upload validates, retains failed inputs, retries, and refreshes datasets", async ({
  page,
}) => {
  let attempts = 0;
  let uploaded = false;

  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({
      json: uploaded
        ? [
            {
              id: "new",
              name: "New dataset",
              example_count: 1,
              uploaded_at: "2026-09-24T00:00:00Z",
            },
            ...datasets,
          ]
        : datasets,
    }),
  );
  await page.route("**/api/studio/eval/datasets/upload", async (route) => {
    attempts++;
    expect(route.request().headers()["content-type"]).toContain(
      "multipart/form-data",
    );
    expect(route.request().postData()).toContain("New dataset");
    if (attempts === 1) {
      await route.fulfill({
        status: 500,
        json: { detail: "Upload failed" },
      });
    } else {
      uploaded = true;
      await route.fulfill({
        json: { dataset_id: "new", name: "New dataset", examples_created: 1 },
      });
    }
  });
  await page.goto("/datasets");
  await expect(
    page.getByRole("button", { name: "New experiment", exact: true }),
  ).toBeEnabled();
  await page
    .getByRole("button", { name: "Upload dataset", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Upload Golden Dataset" });
  await page.screenshot({
    path: "/tmp/golden-upload-empty.png",
    fullPage: true,
  });
  const submit = dialog.getByRole("button", {
    name: "Upload the dataset",
    exact: true,
  });
  await expect(submit).toBeDisabled();
  await expect(
    dialog.getByRole("textbox", { name: "Dataset name (required)" }),
  ).toBeFocused();
  await dialog
    .getByRole("textbox", { name: "Dataset name (required)" })
    .fill("New dataset");
  await dialog.locator('input[type="file"]').setInputFiles({
    name: "dataset.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("input,expected_output\nhello,world\n"),
  });
  await submit.click();
  await expect(dialog.getByRole("alert")).toContainText(
    "The dataset couldn't be uploaded.",
  );
  await page.screenshot({
    path: "/tmp/golden-upload-failure.png",
    fullPage: true,
  });
  await expect(
    dialog.getByRole("textbox", { name: "Dataset name (required)" }),
  ).toHaveValue("New dataset");
  await dialog
    .getByRole("button", { name: "Retry upload", exact: true })
    .click();
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole("cell", { name: "New dataset", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("status")).toContainText(
    "New dataset uploaded. 1 questions are ready for experiments.",
  );
  expect(attempts).toBe(2);
  const success = page
    .getByRole("status")
    .filter({ hasText: "New dataset uploaded." });
  await expect(
    page.locator(".MuiSnackbar-root").filter({ has: success }).first(),
  ).toHaveCSS("position", "fixed");
  await expect(success).toBeInViewport();
  await page.screenshot({
    path: "/tmp/dataset-upload-success-toast.png",
    animations: "disabled",
    fullPage: true,
  });
  await success.getByRole("button", { name: "Close", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("status").filter({ hasText: "New dataset uploaded." }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("cell", { name: "New dataset", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Upload dataset", exact: true })
    .click();
  await expect(
    dialog.getByRole("textbox", { name: "Dataset name (required)" }),
  ).toHaveValue("");
  await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Upload dataset", exact: true }),
  ).toBeFocused();
});

test("dataset pagination, URL filters and viewer permissions work", async ({
  page,
}) => {
  const rows = Array.from({ length: 12 }, (_, index) => ({
    id: String(index),
    name: `Dataset ${index + 1}`,
    example_count: index,
    experiment_count: index % 2,
    uploaded_by: index % 2 ? "Sam" : "Alex",
  }));
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({ json: rows }),
  );
  await page.route("**/api/rbac/access", (route) =>
    route.fulfill({
      json: { isSuperAdmin: false, email: "eval@example.com", ownership: {} },
    }),
  );
  await page.goto("/datasets");
  await expect(
    page.getByRole("button", { name: "Upload dataset", exact: true }),
  ).toBeDisabled();
  await expect(page.getByRole("cell", { name: /^Dataset \d+$/ })).toHaveCount(
    10,
  );
  const pagination = page.getByRole("spinbutton", {
    name: "Page",
    exact: true,
  });
  await pagination.fill("2");
  await pagination.press("Enter");
  await expect(page.getByRole("cell", { name: /^Dataset \d+$/ })).toHaveCount(
    2,
  );
  await page.goto("/datasets?uploadedBy=Sam&experiments=with");
  await expect(page.getByRole("cell", { name: /^Dataset \d+$/ })).toHaveCount(
    6,
  );
  await expect(
    page.getByRole("cell", { name: "Alex", exact: true }),
  ).toHaveCount(0);
});

test("golden dataset template requires a session to download", async ({
  page,
  context,
}) => {
  const sessionCookies = await context.cookies();
  await context.clearCookies();
  expect(await context.cookies()).toEqual([]);
  const denied = await page.request.get("/templates/golden-dataset.csv", {
    maxRedirects: 0,
  });
  expect(denied.status()).toBe(307);
  expect(denied.headers().location).toContain("/signin");
  await context.addCookies(sessionCookies);
  await page.goto("/signin");
  await page.setContent(
    '<a href="/templates/golden-dataset.csv" download="golden-dataset.csv">Download CSV template</a>',
  );
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download CSV template" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("golden-dataset.csv");
  expect(await readFile((await download.path())!, "utf8")).toBe(
    "input,expected_output,expected_skill\r\n",
  );
});

test("golden dataset template, validation states and keyboard removal", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/datasets");
  await page
    .getByRole("button", { name: "Upload dataset", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Upload Golden Dataset" });
  await expect(
    dialog.getByRole("textbox", { name: "Dataset name (required)" }),
  ).toHaveAttribute("required", "");
  const info = dialog.getByRole("img", { name: "CSV format requirements" });
  await info.focus();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Shift+Tab");
  await expect(page.getByRole("tooltip")).toHaveText(
    "CSV (UTF-8) with headers in row. Required: input/question, expected_output. Optional: expected_skill. Limits: up to 500 questions total; 80+ per coworker skill suggested for reliable evaluation.",
  );
  const headingBox = await dialog
    .locator('span[aria-hidden="true"]')
    .filter({ hasText: /^CSV file \(required\)$/ })
    .boundingBox();
  const iconBox = await info.boundingBox();
  expect(Math.abs(headingBox!.y - iconBox!.y)).toBeLessThan(8);
  expect(iconBox!.x - (headingBox!.x + headingBox!.width)).toBeLessThan(20);
  await page.screenshot({ path: "/tmp/golden-upload-tooltip.png" });
  await dialog
    .getByRole("textbox", { name: "Dataset name (required)" })
    .focus();
  await page.screenshot({ path: "/tmp/golden-upload-empty.png" });
  const template = await page.request.get("/templates/golden-dataset.csv");
  expect(template.status()).toBe(200);
  expect(template.headers()["content-type"]).toContain("text/csv");
  expect(template.headers()["content-disposition"]).toContain("attachment");
  const downloadPromise = page.waitForEvent("download");
  await dialog.getByRole("link", { name: "Download CSV template" }).click();
  const download = await downloadPromise;
  expect(await readFile((await download.path())!, "utf8")).toContain(
    "input,expected_output,expected_skill",
  );
  await dialog
    .getByRole("textbox", { name: "Dataset name (required)" })
    .fill("Validation dataset");
  const file = dialog.locator('input[type="file"]');
  const submit = dialog.getByRole("button", {
    name: "Upload the dataset",
    exact: true,
  });
  for (const [state, csv, error] of [
    ["empty", "input,expected_output\n", "This CSV has no questions."],
    ["columns", "input\nhello", "Missing required columns: expected_output"],
    [
      "rows",
      "input,expected_output\n" + "a,b\n".repeat(501),
      "This file has more than 500 questions.",
    ],
    [
      "size",
      "x".repeat(10 * 1024 * 1024 + 1),
      "This file exceeds the upload size limit.",
    ],
  ]) {
    await file.setInputFiles({
      name: `${state}.csv`,
      mimeType: "text/csv",
      buffer: Buffer.from(csv),
    });
    await expect(
      dialog.getByRole("button", { name: "Replace", exact: true }),
    ).toHaveAccessibleDescription(
      new RegExp(error.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
    );
    await expect(submit).toBeDisabled();
    await page.screenshot({
      path: `/tmp/golden-upload-${state}.png`,
      fullPage: true,
    });
  }
  await file.setInputFiles({
    name: "quoted.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      'input,expected_output\n"hello, there","answer\nsecond line"',
    ),
  });
  await expect(submit).toBeEnabled();
  await expect(dialog.getByText(/1 questions/)).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Replace", exact: true }),
  ).toBeFocused();
  await expect(
    dialog.getByRole("button", { name: "Add files", exact: true }),
  ).toHaveCount(0);
  await page.screenshot({
    path: "/tmp/golden-upload-selected.png",
    fullPage: true,
  });
  await expect(
    dialog.getByRole("button", { name: "CSV format requirements" }),
  ).toHaveCount(0);
  await dialog.getByRole("img", { name: "CSV format requirements" }).focus();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Shift+Tab");
  await expect(page.getByRole("tooltip")).toContainText(
    "CSV (UTF-8) with headers in row.",
  );
  await page.setViewportSize({ width: 720, height: 500 });
  await submit.scrollIntoViewIfNeeded();
  await expect(submit).toBeInViewport();
  await page.screenshot({ path: "/tmp/golden-upload-short.png" });
  await dialog.getByRole("button", { name: "Remove", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(dialog.locator('input[type="file"]')).toBeFocused();
  await expect(submit).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Upload dataset", exact: true }),
  ).toBeFocused();
});

test("pending upload cannot be dismissed until the server responds", async ({
  page,
}) => {
  let finishUpload!: () => void;
  const pending = new Promise<void>((resolve) => {
    finishUpload = resolve;
  });

  await page.route("**/api/studio/eval/datasets/upload", async (route) => {
    await pending;
    await route.fulfill({
      json: { dataset_id: "new", name: "Cancel dataset", examples_created: 1 },
    });
  });
  await page.goto("/datasets");
  await page
    .getByRole("button", { name: "Upload dataset", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Upload Golden Dataset" });
  await dialog
    .getByRole("textbox", { name: "Dataset name (required)" })
    .fill("Cancel dataset");
  await dialog.locator('input[type="file"]').setInputFiles({
    name: "valid.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("input,expected_output\na,b"),
  });
  await dialog
    .getByRole("button", { name: "Upload the dataset", exact: true })
    .click();
  await expect(dialog.getByRole("status")).toHaveText("Uploading CSV...");
  await expect(
    dialog.getByRole("textbox", { name: "Dataset name (required)" }),
  ).toHaveAttribute("readonly", "");
  await page.screenshot({
    path: "/tmp/golden-upload-uploading.png",
    fullPage: true,
  });
  await page.keyboard.press("Escape");
  await dialog.getByRole("button", { name: "Close", exact: true }).click();
  await expect(dialog).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Cancel", exact: true }),
  ).toBeDisabled();
  finishUpload();
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByText(
      "Cancel dataset uploaded. 1 questions are ready for experiments.",
    ),
  ).toBeVisible();
});
