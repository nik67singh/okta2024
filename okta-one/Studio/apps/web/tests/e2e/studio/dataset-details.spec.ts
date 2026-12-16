import { expect, test } from "@playwright/test";
import { config } from "dotenv";
import { encode } from "next-auth/jwt";
import axe from "axe-core";
import { readFile } from "node:fs/promises";
import { policies } from "../../../.storybook/fixtures";

config({ path: ".env.local" });
const datasetId = "a2c10f47-5a03-48d0-a144-80cab63e235e";
const base = `/datasets/${datasetId}`;
test("running dataset banners expand with keyboard and keep collapsed runs polling", async ({
  page,
}) => {
  const polled = new Set<string>();
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({
      json: ["First", "Second", "Third"].map((name) => ({
        ...dataset,
        id: name,
        name,
        active_run: { eval_id: name },
      })),
    }),
  );
  await page.route("**/api/studio/eval/status/*", (route) => {
    const id = new URL(route.request().url()).pathname.split("/").pop()!;
    polled.add(id);
    return route.fulfill({
      json: {
        eval_id: id,
        status: "running",
        total: 100,
        completed: 20,
        permissions: { canCancel: true },
      },
    });
  });
  await page.goto("/datasets");
  await expect(
    page.getByText(/An experiment is running on First/),
  ).toBeVisible();
  await expect(
    page.getByText(/An experiment is running on Second/),
  ).toBeHidden();
  await expect.poll(() => polled.size).toBe(3);
  const more = page.getByRole("button", { name: "View more (2)" });
  await expect(more).toHaveAttribute("aria-expanded", "false");
  const banner = page
    .getByRole("status")
    .filter({ hasText: "An experiment is running on First" });
  await expect(
    banner.getByRole("link", { name: "First", exact: true }),
  ).toHaveAttribute("href", "/datasets/First/experiments");
  await expect(banner).not.toContainText("20 of 100 questions");
  await expect(banner).not.toContainText("continue if you leave");
  await page.screenshot({
    path: "/tmp/dataset-banners-collapsed.png",
    fullPage: true,
  });
  await more.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByText(/An experiment is running on Third/),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Cancel run", exact: true }),
  ).toHaveCount(3);
  const less = page.getByRole("button", { name: "View less" });
  const labelLeft = await less.evaluate((button) => {
    const range = document.createRange();
    range.selectNodeContents(button);
    return range.getBoundingClientRect().left;
  });
  const cancelBounds = await banner
    .getByRole("link", { name: "Cancel run", exact: true })
    .last()
    .boundingBox();
  const toggleBounds = await less.boundingBox();
  expect(cancelBounds).not.toBeNull();
  expect(toggleBounds).not.toBeNull();
  expect(Math.abs(labelLeft - cancelBounds!.x)).toBeLessThanOrEqual(2);
  expect(
    toggleBounds!.y - (cancelBounds!.y + cancelBounds!.height),
  ).toBeGreaterThanOrEqual(8);
  await page.screenshot({
    path: "/tmp/dataset-banners-expanded.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "View less" }).press("Enter");
  await expect(
    page.getByText(/An experiment is running on Third/),
  ).toBeHidden();
  await expect(more).toBeFocused();
});

for (const terminal of ["completed", "cancelled"] as const) {
  test(`dataset list announces ${terminal} runs`, async ({ page }) => {
    let status = "running";
    let cancellations = 0;
    await page.route("**/api/studio/eval/datasets?*", (route) =>
      route.fulfill({
        json: [
          {
            ...dataset,
            active_run: status === "running" ? { eval_id: "notice-job" } : null,
          },
          {
            ...dataset,
            id: "other-dataset",
            name: "Other dataset",
            active_run: null,
          },
        ],
      }),
    );
    await page.route("**/api/studio/eval/status/notice-job", (route) =>
      route.fulfill({
        json: {
          eval_id: "notice-job",
          experiment_id: "notice-session",
          status,
          total: 500,
          completed: 20,
          permissions: { canCancel: true },
        },
      }),
    );
    await page.route("**/api/studio/eval/cancel/notice-job", (route) => {
      cancellations++;
      status = "cancelled";
      return route.fulfill({ json: { status } });
    });
    await page.setViewportSize({ width: 1600, height: 1000 });
    await page.goto("/datasets", { waitUntil: "domcontentloaded" });
    await expect(
      page.getByText(`An experiment is running on ${dataset.name}.`, {
        exact: false,
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: "New experiment for Other dataset" }),
    ).toHaveAttribute("aria-disabled", "true");
    await expect(
      page.getByRole("button", { name: "Cancel", exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: `/tmp/dataset-list-running-${terminal}.png`,
      fullPage: true,
    });
    if (terminal === "cancelled") {
      await page.getByRole("link", { name: "Cancel run", exact: true }).focus();
      await page.keyboard.press("Enter");
    } else {
      status = "completed";
    }
    const message =
      terminal === "cancelled"
        ? `Run canceled for ${dataset.name}. You can start another run.`
        : `Run completed for ${dataset.name}. Results are ready.`;
    await expect(page.getByText(message)).toBeVisible({ timeout: 15_000 });
    await page.addScriptTag({ content: axe.source });
    const violations = await page.evaluate(async () => {
      const notifications = Array.from(
        document.querySelectorAll('[role="status"]'),
      );
      const engine = (window as unknown as { axe: typeof axe }).axe;
      return (await engine.run(notifications)).violations.map(({ id }) => id);
    });
    expect(violations).toEqual([]);
    await page.screenshot({
      path: `/tmp/dataset-list-${terminal}.png`,
      fullPage: true,
    });
    await expect(
      page.getByRole("link", { name: `New experiment for ${dataset.name}` }),
    ).toBeVisible();
    if (terminal === "cancelled") {
      expect(cancellations).toBe(1);
      await page
        .getByRole("button", { name: "Close experiment confirmation" })
        .focus();
      await page.keyboard.press("Enter");
    }
    await expect(page.getByText(message)).not.toBeVisible({ timeout: 12_000 });
  });
}

test("experiment agent lists expand within a bounded cell", async ({
  page,
}) => {
  await page.route("**/api/studio/eval/datasets/*/experiments?*", (route) =>
    route.fulfill({
      json: [
        {
          id: "large-session",
          eval_id: "large-eval",
          name: "Large agent experiment",
          status: "completed",
          eval_type: "routing_quality",
          skill_ids: Array.from(
            { length: 100 },
            (_, index) => `agent-${index}`,
          ),
          skill_names: Array.from(
            { length: 100 },
            (_, index) => `Agent ${index}`,
          ),
        },
      ],
    }),
  );
  await page.setViewportSize({ width: 1700, height: 1000 });
  await page.goto(`${base}/experiments`);
  const cell = page
    .getByRole("cell")
    .filter({ hasText: "100 coworker skills" });
  await expect(cell.getByRole("link")).toHaveCount(3);
  const more = cell.getByRole("button", { name: "View more (97)" });
  await more.focus();
  await page.keyboard.press("Enter");
  await expect(cell.getByRole("link")).toHaveCount(100);
  const list = cell.getByRole("list");
  expect(
    await list.evaluate(
      (element) => element.scrollHeight > element.clientHeight,
    ),
  ).toBe(true);
  expect((await list.boundingBox())!.height).toBeLessThanOrEqual(192);
  await page.screenshot({
    path: "/tmp/experiment-agent-list-expanded.png",
    fullPage: true,
  });
  await cell.getByRole("button", { name: "View less" }).click();
  await expect(cell.getByRole("link")).toHaveCount(3);
});
test("dataset links navigate before experiment data finishes loading", async ({
  page,
}) => {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(
    `**/api/studio/eval/datasets/${datasetId}/experiments?*`,
    async (route) => {
      await pending;
      await route.fulfill({ json: [] });
    },
  );
  await page.goto("/datasets");
  const documents: string[] = [];
  page.on("request", (request) => {
    if (request.isNavigationRequest() && request.resourceType() === "document")
      documents.push(request.url());
  });
  try {
    const link = page.getByRole("link", { name: dataset.name, exact: true });
    await link.focus();
    await link.press("Enter");
    await expect(page).toHaveURL(`${base}/experiments`);
    await expect(
      page.getByRole("heading", { name: dataset.name, exact: true }),
    ).toBeVisible();
    expect(documents).toEqual([]);
  } finally {
    release();
  }
});

test("dataset navigation stays client-side through creation and experiment details", async ({
  page,
}) => {
  await page.goto("/datasets");
  await expect(
    page.getByRole("link", { name: dataset.name, exact: true }),
  ).toBeVisible();
  const documents: string[] = [];
  page.on("request", (request) => {
    if (request.isNavigationRequest() && request.resourceType() === "document")
      documents.push(request.url());
  });
  await page
    .getByRole("link", {
      name: `New experiment for ${dataset.name}`,
      exact: true,
    })
    .click();
  await expect(page).toHaveURL(
    `/datasets/experiments/new?datasetId=${datasetId}`,
  );
  await page.getByRole("link", { name: "Cancel", exact: true }).click();
  await expect(page).toHaveURL(`${base}/experiments`);
  await page
    .getByRole("link", { name: "Support experiment", exact: true })
    .click();
  await expect(page).toHaveURL(new RegExp(`${base}/experiments/session-1`));
  await expect(
    page.getByRole("heading", { name: "Support experiment", exact: true }),
  ).toBeVisible();
  expect(documents).toEqual([]);
});
test("embedded dataset previews expand with keyboard and update without fetching experiment lists", async ({
  page,
}) => {
  let active = true;
  let cancelled = 0;
  let forbiddenReads = 0;
  let datasetReads = 0;
  let statusReads = 0;
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const preview = (index: number) => ({
    id:
      index === 4
        ? "79fe8a96-d45a-436d-b43a-7fb4be297777"
        : `embedded-session-${index}`,
    eval_id: `embedded-eval-${index}`,
    status: index === 0 && active ? "running" : "completed",
    created_at: "2026-09-27T00:00:00Z",
    skill_ids: ["a", "b"],
    skill_names: ["Support", "Sales"],
    eval_type: "routing_quality",
    total: 500,
    completed: index === 0 && active ? 20 : 500,
    metrics: { routing_accuracy: 0.9, correctness: 0.9, hallucination: 0.95 },
  });
  await page.route("**/api/studio/eval/datasets?*", (route) => {
    datasetReads++;
    return route.fulfill({
      json: [
        {
          ...dataset,
          name: "Expandable support",
          description: "500 clustered questions with a long descriptive label",
          experiment_count: 56,
          active_run: active ? { eval_id: "embedded-eval-0" } : null,
          last_run_at: "2026-09-27",
          last_run_by: "Builder",
          experiments: Array.from({ length: 5 }, (_, index) => preview(index)),
        },
        {
          id: "idle",
          name: "Idle dataset",
          experiment_count: 0,
          experiments: [],
        },
        { id: "unknown", name: "Legacy dataset", experiment_count: 4 },
        ...Array.from({ length: 8 }, (_, index) => ({
          id: `extra-${index}`,
          name: `Extra dataset ${index}`,
          experiment_count: 0,
          experiments: [],
        })),
      ],
    });
  });
  await page.route("**/api/studio/eval/datasets/*/experiments?*", (route) => {
    forbiddenReads++;
    return route.fulfill({ json: [] });
  });
  await page.route("**/api/studio/eval/experiments/*/results*", (route) => {
    forbiddenReads++;
    return route.fulfill({ json: {} });
  });
  await page.route("**/api/studio/eval/status/*", (route) => {
    statusReads++;
    const id = new URL(route.request().url()).pathname.split("/").at(-1);
    if (id !== "embedded-eval-0") forbiddenReads++;
    return route.fulfill({
      json: {
        eval_id: id,
        experiment_id: "embedded-session-0",
        status: active ? "running" : "cancelled",
        total: 500,
        completed: active ? 20 : 21,
        permissions: { canCancel: true },
      },
    });
  });
  await page.route("**/api/studio/eval/cancel/embedded-eval-0", (route) => {
    cancelled++;
    active = false;
    return route.fulfill({ json: { status: "cancelled" } });
  });
  await page.setViewportSize({ width: 2200, height: 1100 });
  await page.goto("/datasets");
  const support = page.getByRole("row").filter({
    has: page.getByRole("link", { name: "Expandable support", exact: true }),
  });
  await expect(support.getByText("56", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("spinbutton", { name: "Rows per page" }),
  ).toHaveValue("10");
  await support.getByRole("button", { name: "Expand", exact: true }).focus();
  await page.keyboard.press("Enter");
  const expanded = page.getByRole("region", {
    name: "Experiments for Expandable support",
  });
  await expect(
    expanded.getByRole("columnheader", { name: "Status", exact: true }),
  ).toBeVisible();
  await expect(
    expanded.getByRole("link", { name: "embedded-session-0", exact: true }),
  ).toHaveAttribute("href", `${base}/experiments/embedded-session-0`);
  await expect(
    expanded.getByRole("link", { name: "2 coworker skills" }).first(),
  ).toHaveAttribute("href", `${base}/experiments/embedded-session-0`);
  await expect(
    expanded.getByText("Showing 5 latest of 56 experiments"),
  ).toBeVisible();
  await expect(
    expanded.getByRole("button", { name: "Rerun" }).first(),
  ).toBeDisabled();
  await expect(
    support.getByRole("link", {
      name: "New experiment for Expandable support",
    }),
  ).toHaveAttribute("aria-disabled", "true");
  const idle = page.getByRole("row").filter({
    has: page.getByRole("link", { name: "Idle dataset", exact: true }),
  });
  await expect(
    idle.getByRole("link", { name: "New experiment for Idle dataset" }),
  ).toHaveAttribute("aria-disabled", "true");
  await idle.getByRole("button", { name: "Expand", exact: true }).click();
  await expect(
    page
      .getByRole("region", { name: "Experiments for Idle dataset" })
      .getByRole("heading", {
        name: "No experiments have been run on this dataset.",
      }),
  ).toBeVisible();
  await expect(expanded).toBeVisible();
  const previousDatasetReads = datasetReads;
  const previousStatusReads = statusReads;
  await expect
    .poll(() => statusReads, { timeout: 10_000 })
    .toBeGreaterThan(previousStatusReads);
  expect(datasetReads).toBe(previousDatasetReads);
  await page.addScriptTag({ content: axe.source });
  expect(
    await expanded.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map((v) => v.id);
    }),
  ).toEqual([]);
  await page.screenshot({
    path: "/tmp/dataset-previews-desktop.png",
    fullPage: true,
  });
  await expanded.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(
    expanded.getByRole("button", { name: "Cancel", exact: true }),
  ).toHaveCount(0);
  await expect(
    expanded.getByRole("button", { name: "Rerun" }).first(),
  ).toBeEnabled();
  await expect(
    support.getByRole("link", {
      name: "New experiment for Expandable support",
    }),
  ).not.toHaveAttribute("aria-disabled", "true");
  expect(cancelled).toBe(1);
  expect(forbiddenReads).toBe(0);
  await page.setViewportSize({ width: 1024, height: 600 });
  await page.screenshot({
    path: "/tmp/dataset-previews-short.png",
    fullPage: true,
  });
  // Odyssey keeps the toggle's accessible name as Expand in both states.
  await support.getByRole("button", { name: "Expand", exact: true }).click();
  await expect(expanded).toHaveCount(0);
  await page.getByRole("searchbox", { name: /Search/ }).fill("Legacy");
  await page
    .getByRole("row")
    .filter({
      has: page.getByRole("link", { name: "Legacy dataset", exact: true }),
    })
    .getByRole("button", { name: "Expand", exact: true })
    .click();
  await expect(
    page.getByText("Experiment previews are unavailable for this dataset."),
  ).toBeVisible();
  await page.getByRole("searchbox", { name: /Search/ }).fill("");
  await page.getByRole("button", { name: "Next page", exact: true }).click();
  await expect(
    page.getByRole("link", { name: "Extra dataset 7", exact: true }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
test("embedded preview agent links open details and rerun opens the existing form", async ({
  page,
}) => {
  let submissions = 0;
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({
      json: [
        {
          ...dataset,
          experiments: [
            {
              id: "session-1",
              eval_id: "preview-job",
              status: "completed",
              skill_ids: ["agent"],
              skill_names: ["Support"],
              eval_type: "routing_quality",
            },
          ],
        },
      ],
    }),
  );
  await page.route("**/api/studio/eval/status/preview-job", (route) =>
    route.fulfill({
      json: {
        eval_id: "preview-job",
        experiment_id: "session-1",
        dataset_id: datasetId,
        status: "completed",
        completed: 1,
        total: 1,
        skill_ids: ["agent"],
        skill_names: ["Support"],
        eval_type: "routing_quality",
      },
    }),
  );
  await page.route("**/api/studio/eval/run-routing", (route) => {
    submissions++;
    return route.fulfill({
      status: 500,
      json: { detail: "Unexpected submission" },
    });
  });
  await page.goto("/datasets");
  await page.getByRole("button", { name: "Expand", exact: true }).click();
  await page.getByRole("link", { name: /^1 coworker skill/ }).focus();
  const newTab = page.waitForEvent("popup");
  await page.keyboard.press("Enter");
  const detailPage = await newTab;
  await expect(detailPage).toHaveURL(`${base}/experiments/session-1`);
  await expect(page).toHaveURL(/\/datasets$/);
  await detailPage.close();
  await page.getByRole("button", { name: "Rerun", exact: true }).click();
  await expect(page).toHaveURL(
    `/datasets/experiments/new?datasetId=${datasetId}&rerunEvalId=preview-job`,
  );
  await expect(
    page.getByRole("combobox", { name: "Coworker skills to test" }),
  ).toHaveText("Support");
  expect(submissions).toBe(0);
});

for (const fromDataset of [false, true]) {
  test(`Cancel creation returns to ${fromDataset ? "dataset details" : "datasets"} without starting a run`, async ({
    page,
  }) => {
    let submissions = 0;
    await page.route("**/api/studio/eval/run-routing", (route) => {
      submissions++;
      return route.fulfill({
        status: 500,
        json: { detail: "Unexpected submission" },
      });
    });
    await page.goto(
      `/datasets/experiments/new${fromDataset ? `?datasetId=${datasetId}` : ""}`,
    );
    await page
      .getByRole("textbox", { name: /Description/ })
      .fill("Unsubmitted draft");
    const cancel = page.getByRole("link", { name: "Cancel", exact: true });
    await expect(cancel).toHaveAttribute(
      "href",
      fromDataset ? `${base}/experiments` : "/datasets",
    );
    await cancel.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(
      fromDataset ? `${base}/experiments` : "/datasets",
    );
    await expect(
      page.getByRole("heading", {
        name: fromDataset ? dataset.name : "Dataset and experiments",
        exact: true,
      }),
    ).toBeVisible();
    expect(submissions).toBe(0);
  });
}

test("dataset list has the product title and run banners stay on dataset details", async ({
  page,
}) => {
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({
      json: [{ ...dataset, active_run: { eval_id: "cancel-job" } }],
    }),
  );
  await page.route("**/api/studio/eval/status/cancel-job", (route) =>
    route.fulfill({
      json: {
        eval_id: "cancel-job",
        experiment_id: "session-1",
        status: "cancelling",
        total: 2,
        completed: 1,
      },
    }),
  );
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/datasets");
  await expect(
    page.getByRole("heading", { name: "Dataset and experiments", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText(
      "Chat with coworker skills in a routing environment or run eval to improve coworker skill quality",
      { exact: true },
    ),
  ).toBeVisible();
  await expect(page.getByText(/Other runs.*unavailable/)).toHaveCount(0);
  await page.screenshot({ path: "/tmp/dataset-title-no-banner.png" });
  await page.getByRole("link", { name: dataset.name, exact: true }).click();
  await expect(page).toHaveURL(`${base}/experiments`);
  await expect(
    page.getByText(
      `Canceling the run on ${dataset.name}. Other runs on this dataset remain unavailable until cancellation finishes.`,
      { exact: true },
    ),
  ).toBeVisible();
  await page.screenshot({ path: "/tmp/dataset-detail-cancelling-banner.png" });
});

test("creation submits description, shows a dismissible confirmation and uses updated dates", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.route("**/api/studio/skills", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({
      json: [
        { ...dataset, updated_at: "2026-09-26T10:00:00Z" },
        {
          ...dataset,
          id: "legacy",
          name: "Legacy dataset",
          uploaded_at: "2020-01-01T00:00:00Z",
        },
      ],
    }),
  );
  let submitted: Record<string, unknown> | undefined;
  await page.route("**/api/studio/eval/run-routing", (route) => {
    submitted = route.request().postDataJSON();
    return route.fulfill({ json: { eval_id: "created-job" } });
  });
  await page.route("**/api/studio/eval/status/created-job", (route) =>
    route.fulfill({
      json: {
        eval_id: "created-job",
        experiment_id: "session-1",
        status: "running",
        total: 2,
        completed: 0,
      },
    }),
  );
  await page.goto("/datasets/experiments/new");
  await page
    .getByRole("textbox", { name: /Description/ })
    .fill("Support regression");
  await page.getByRole("combobox", { name: "Evaluation metrics" }).click();
  await page
    .getByRole("option", {
      name: "Routing accuracy, answer correctness, and hallucination",
      exact: true,
    })
    .click();
  await page
    .getByRole("button", { name: "Select coworker skills", exact: true })
    .click();
  await page
    .getByRole("checkbox", { name: /Test against all active coworker skills/ })
    .check();
  await page
    .getByRole("button", { name: "Use selected coworker skills" })
    .click();
  await page
    .getByRole("button", { name: "Select dataset", exact: true })
    .click();
  const drawer = page.getByRole("dialog", {
    name: "Select dataset",
    exact: true,
  });
  await expect(
    drawer.getByRole("columnheader", { name: /Last Updated/ }),
  ).toBeVisible();
  await expect(
    drawer
      .getByRole("row")
      .filter({ hasText: "Legacy dataset" })
      .getByText("-", { exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: "/tmp/dataset-last-updated.png" });
  await drawer
    .getByRole("radio", {
      name: `Select dataset: ${dataset.name}`,
      exact: true,
    })
    .check();
  await drawer.getByRole("button", { name: "Use selected dataset" }).click();
  await page.screenshot({ path: "/tmp/experiment-description.png" });
  await page.getByRole("button", { name: "Start the experiment" }).click();
  await expect(page).toHaveURL(`${base}/experiments`);
  expect(submitted).toMatchObject({
    dataset_id: datasetId,
    description: "Support regression",
    all_active: true,
  });
  const confirmation = page
    .getByRole("status")
    .filter({ hasText: `Experiment started for ${dataset.name}.` });
  await expect(confirmation).toBeVisible();
  await page.addScriptTag({ content: axe.source });
  expect(
    await confirmation.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map(
        (violation) => violation.id,
      );
    }),
  ).toEqual([]);
  await page.screenshot({ path: "/tmp/experiment-created-toast.png" });
  await page.setViewportSize({ width: 1024, height: 600 });
  await page.screenshot({ path: "/tmp/experiment-created-toast-short.png" });
  await confirmation.getByRole("button").focus();
  await page.keyboard.press("Enter");
  await expect(confirmation).toHaveCount(0);
  await page.reload();
  await expect(confirmation).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("failed creation preserves the description and never announces success", async ({
  page,
}) => {
  await page.route("**/api/studio/eval/status/original", (route) =>
    route.fulfill({
      json: {
        eval_id: "original",
        dataset_id: datasetId,
        status: "completed",
        total: 2,
        completed: 2,
        skill_ids: ["support"],
        skill_names: ["Support"],
        eval_type: "routing_quality",
        description: "Original description",
      },
    }),
  );
  await page.route("**/api/studio/eval/run-routing", (route) =>
    route.fulfill({ status: 403, json: { detail: "Forbidden" } }),
  );
  await page.goto(
    `/datasets/experiments/new?datasetId=${datasetId}&rerunEvalId=original`,
  );
  await page.getByRole("button", { name: "Start the experiment" }).click();
  const error = page
    .getByRole("region", { name: "New experiment", exact: true })
    .getByRole("alert");
  await expect(error).toContainText(
    "You do not have permission to start this experiment.",
  );
  await expect(page.getByRole("textbox", { name: /Description/ })).toHaveValue(
    "Original description",
  );
  await expect(
    page.getByRole("status").filter({ hasText: "Experiment started" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Dismiss experiment error" }).focus();
  await page.keyboard.press("Enter");
  await expect(error).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: /Description/ })).toHaveValue(
    "Original description",
  );
});

test("natural completion unlocks both tabs and status polling stops", async ({
  page,
}) => {
  let status = "running";
  let statusRequests = 0;
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({
      json: [{ ...dataset, active_run: { eval_id: "completion-job" } }],
    }),
  );
  await page.route("**/api/studio/eval/status/completion-job", (route) => {
    statusRequests++;
    return route.fulfill({
      json: {
        eval_id: "completion-job",
        experiment_id: "session-1",
        status,
        total: 2,
        completed: status === "running" ? 1 : 2,
      },
    });
  });
  await page.goto(`${base}/questions`);
  const create = page.getByRole("button", {
    name: "New experiment",
    exact: true,
  });
  await expect(create).toHaveAttribute("aria-disabled", "true");
  status = "completed";
  await expect(create).not.toHaveAttribute("aria-disabled", "true", {
    timeout: 12000,
  });
  await page.getByRole("tab", { name: /Experiments/ }).click();
  await expect(create).not.toHaveAttribute("aria-disabled", "true");
  const requestsAfterCompletion = statusRequests;
  await page.waitForTimeout(5500);
  expect(statusRequests).toBe(requestsAfterCompletion);
  await page.goto("/play");
  await page.waitForTimeout(5500);
  expect(statusRequests).toBe(requestsAfterCompletion);
});
test("rerun direct links retry configuration failures without submitting", async ({
  page,
}) => {
  let fails = true;
  let submissions = 0;
  await page.route("**/api/studio/eval/status/review-eval", (route) =>
    route.fulfill(
      fails
        ? { status: 503, json: { detail: "Unavailable" } }
        : {
            json: {
              eval_id: "review-eval",
              dataset_id: datasetId,
              eval_type: "routing_quality",
              skill_ids: ["agent"],
              skill_names: ["Support"],
              status: "completed",
              total: 2,
              completed: 2,
            },
          },
    ),
  );
  await page.route(
    "**/api/studio/eval/experiments/review-eval/rerun",
    (route) => {
      submissions++;
      return route.fulfill({
        status: 500,
        json: { detail: "Unexpected submission" },
      });
    },
  );
  await page.goto(
    `/datasets/experiments/new?datasetId=${datasetId}&rerunEvalId=review-eval`,
  );
  await expect(
    page
      .getByRole("alert")
      .filter({ hasText: "original experiment configuration" }),
  ).toBeVisible({ timeout: 20000 });
  await expect(
    page.getByRole("button", { name: "Start the experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
  fails = false;
  await page.getByRole("button", { name: "Retry" }).focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("combobox", { name: "Coworker skills to test" }),
  ).toHaveText("Support");
  await expect(
    page.getByRole("button", { name: "Start the experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
  expect(submissions).toBe(0);
});

test("visible experiment configuration lookups are cached and failures stay in their row", async ({
  page,
}) => {
  const requests: string[] = [];
  await page.route(
    `**/api/studio/eval/datasets/${datasetId}/experiments?*`,
    (route) =>
      route.fulfill({
        json: Array.from({ length: 6 }, (_, index) => ({
          id: `session-${index}`,
          eval_id: `config-${index}`,
          name: `Run ${index}`,
          status: "completed",
          skill_names: [`Legacy ${index}`],
        })),
      }),
  );
  await page.route("**/api/studio/eval/status/config-*", (route) => {
    const id = new URL(route.request().url()).pathname.split("/").at(-1)!;
    requests.push(id);
    return route.fulfill(
      id === "config-1"
        ? { status: 403, json: { detail: "Forbidden" } }
        : {
            json: {
              eval_id: id,
              dataset_id: datasetId,
              eval_type: "routing_quality",
              skill_ids: [id],
              skill_names: [`Agent ${id}`],
              status: "completed",
              total: 1,
              completed: 1,
            },
          },
    );
  });
  await page.goto(`${base}/experiments`);
  await expect(
    page.getByRole("link", { name: "Agent config-0", exact: true }),
  ).toBeVisible();
  const initialRequests = requests.filter((id) => id === "config-0").length;
  expect(requests).not.toContain("config-5");
  await expect(page.getByText("Legacy 1", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(
    page.getByRole("link", { name: "Agent config-5", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Previous page" }).click();
  await expect(
    page.getByRole("link", { name: "Agent config-0", exact: true }),
  ).toBeVisible();
  expect(requests.filter((id) => id === "config-0")).toHaveLength(
    initialRequests,
  );
});
test("experiment columns use configuration and history download exports every page", async ({
  page,
}) => {
  const rows = Array.from({ length: 21 }, (_, index) => ({
    id: `history-${index}`,
    eval_id: `eval-${index}`,
    name: `History ${index}`,
    status: "completed",
    description: "Original experiment description",
    eval_type: "routing_quality",
    skill_ids: ["support-agent"],
    skill_names: ["Support"],
    metrics: { routing_accuracy: 0.95, correctness: 0.93, hallucination: 0.9 },
  }));
  await page.route(
    `**/api/studio/eval/datasets/${datasetId}/experiments?*`,
    (route) => {
      const params = new URL(route.request().url()).searchParams;
      const offset = Number(params.get("offset") ?? 0);
      const limit = Number(params.get("limit") ?? 20);
      return route.fulfill({ json: rows.slice(offset, offset + limit) });
    },
  );
  await page.setViewportSize({ width: 1600, height: 900 });
  await page.goto(`${base}/questions`);
  await expect(page.getByRole("table")).toBeVisible();
  await page.addScriptTag({ content: axe.source });
  const baselineViolations = await page.evaluate(async () => {
    const { axe } = window as unknown as { axe: typeof import("axe-core") };
    return (
      await axe.run(document.querySelector("#studio-main-content")!)
    ).violations.map((v) => v.id);
  });
  await page.goto(`${base}/experiments`);
  await expect(
    page.getByRole("columnheader", { name: "Evaluation Metrics", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("columnheader", { name: "Description", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Support", exact: true }).first(),
  ).toHaveAttribute("href", "/coworker-skills/support-agent");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download", exact: true }).click();
  const file = await download;
  const csv = await readFile((await file.path())!, "utf8");
  expect(csv).toContain('"history-20"');
  expect(csv).toContain('"hallucination_rate"');
  expect(csv).not.toContain("expected_output");
  await page.addScriptTag({ content: axe.source });
  const experimentViolations = await page.evaluate(async () => {
    const { axe } = window as unknown as { axe: typeof import("axe-core") };
    return (
      await axe.run(document.querySelector("#studio-main-content")!)
    ).violations.map((v) => v.id);
  });
  expect(
    experimentViolations.filter((id) => !baselineViolations.includes(id)),
  ).toEqual([]);
  await page.screenshot({
    path: "/tmp/experiment-columns.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 1024, height: 600 });
  await page.evaluate(() => {
    document.documentElement.style.zoom = "1.25";
  });
  await page.screenshot({
    path: "/tmp/experiment-columns-short.png",
    fullPage: true,
  });
});
test("dataset metadata loading uses the shared detail skeleton", async ({
  page,
}) => {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/studio/eval/datasets?*", async (route) => {
    await pending;
    await route.fulfill({ json: [dataset] });
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1440, height: 900 });
  try {
    await page.goto(`${base}/experiments`);
    const loading = page.locator('section[aria-busy="true"]');
    await expect(loading).toBeVisible();
    await expect(loading.getByRole("status")).toHaveCount(1);
    await expect(loading.getByRole("link")).toBeVisible();
    await expect(loading.getByRole("progressbar")).toHaveCount(0);
    await page.addScriptTag({ content: axe.source });
    expect(
      await page.evaluate(async () => {
        const { axe } = window as unknown as { axe: typeof import("axe-core") };
        return (
          await axe.run(document.querySelector('section[aria-busy="true"]')!)
        ).violations.map((v) => v.id);
      }),
    ).toEqual([]);
    await loading.getByRole("link").focus();
    await expect(loading.getByRole("link")).toBeFocused();
    const shimmer = loading.locator(".MuiSkeleton-root").first();
    expect(
      await shimmer.evaluate(
        (node) => getComputedStyle(node, "::after").animationName,
      ),
    ).toBe("none");
    await page.screenshot({ path: "/tmp/detail-skeleton-desktop.png" });
    await page.setViewportSize({ width: 768, height: 500 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({ path: "/tmp/detail-skeleton-short.png" });
  } finally {
    release();
  }
  await expect(page.getByRole("heading", { name: dataset.name })).toBeVisible();
  await expect(page.locator('section[aria-busy="true"]')).toHaveCount(0);
});
test("legacy dataset links redirect and the Studio logo opens home", async ({
  page,
}) => {
  const redirectResponse = await page.request.get(
    `/eval-new/dataset-experiments/${datasetId}/questions?search=Support`,
    { maxRedirects: 0 },
  );
  expect(redirectResponse.status()).toBe(307);
  expect(redirectResponse.headers().location).toBe(
    `${base}/questions?search=Support`,
  );
  const invalidResponse = await page.request.get("/eval-new/play/extra");
  expect(invalidResponse.status()).toBe(404);
  await page.goto(
    `/eval-new/dataset-experiments/${datasetId}/questions?search=Support`,
  );
  await expect(page).toHaveURL(`${base}/questions?search=Support`);
  const homeLink = page.getByRole("link", { name: "Okta One Studio home" });
  await homeLink.hover();
  await expect(homeLink.locator("#studio-side-nav-brand")).toHaveCSS(
    "cursor",
    "pointer",
  );
  await homeLink.click();
  await expect(page).toHaveURL("/", { timeout: 20_000 });
});
test("sidebar collapses, remembers state, and navigates grouped eval pages", async ({
  page,
}) => {
  const sidebarErrors: string[] = [];
  page.on("console", (message) => {
    if (
      message.type() === "error" &&
      /Cannot update a component|boolean attribute.*inert|inert.*boolean attribute/.test(
        message.text(),
      )
    ) {
      sidebarErrors.push(message.text());
    }
  });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.route("**/api/studio/skills**", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.goto("/datasets");
  const navigation = page.getByRole("navigation");
  const toggle = navigation.getByRole("button", { name: "Close navigation" });
  const main = page.locator("#studio-main-content");
  const expanded = await main.boundingBox();
  await expect(
    navigation.getByRole("link", { name: "Dataset & experiments" }),
  ).toHaveAttribute("aria-current", "page");
  await page.screenshot({ path: "/tmp/sidebar-expanded.png" });
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(
    navigation.getByRole("button", { name: "Open navigation" }),
  ).toHaveAttribute("aria-expanded", "false");
  await expect
    .poll(async () => (await main.boundingBox())!.width)
    .toBeGreaterThan(expanded!.width);
  const datasetLink = navigation.locator('a[href="/datasets"]');
  await expect(
    navigation.locator('[data-se="collapsible-region"]'),
  ).toHaveAttribute("inert", "");
  await datasetLink.evaluate((link: HTMLAnchorElement) => link.focus());
  await expect(datasetLink).not.toBeFocused();
  await page.screenshot({ path: "/tmp/sidebar-collapsed.png" });
  await page.reload();
  const documents: string[] = [];
  page.on("request", (request) => {
    if (request.isNavigationRequest() && request.resourceType() === "document")
      documents.push(request.url());
  });
  await navigation.getByRole("button", { name: "Open navigation" }).click();
  await navigation
    .getByRole("link", { name: "Chat with coworker skills" })
    .click();
  await expect(page).toHaveURL("/play", { timeout: 20_000 });
  await navigation.getByRole("link", { name: "Dataset & experiments" }).click();
  await expect(page).toHaveURL("/datasets");
  await page.goBack();
  await expect(page).toHaveURL("/play");
  await page.goForward();
  await expect(page).toHaveURL("/datasets");
  expect(sidebarErrors).toEqual([]);
  await navigation.getByRole("link", { name: "Okta One Studio home" }).click();
  await expect(page).toHaveURL("/");
  expect(documents).toEqual([]);
});

test("legacy test is gone while dashboard actions use replacement pages", async ({
  page,
}) => {
  const response = await page.goto("/test");
  expect(response?.status()).toBe(404);
  await expect(page).toHaveURL("/test");
  await page.goto("/");
  await expect(
    page.getByRole("button", { name: /Create coworker skill/i }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Manage data collections/i }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Create data source/i }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Test your coworker skill/i }),
  ).toBeVisible();
  await expect(page.locator('a[href="/test"]')).toHaveCount(0);
});

test("retained RAG screen renders for authorized users", async ({ page }) => {
  await page.route("**/api/auth/session", (route) =>
    route.fulfill({
      json: {
        user: {
          id: "eval-test",
          name: "Eval Tester",
          email: "eval@example.com",
        },
        groups: [
          process.env.NEXT_PUBLIC_UDP_RAG_ADMIN_GROUP || "udp-rag-test-admins",
        ],
        expires: "2099-01-01T00:00:00Z",
      },
    }),
  );
  await page.route("**/api/fastapi/rag/access", (route) =>
    route.fulfill({ json: { enabled: true } }),
  );
  await page.route("**/api/fastapi/rag/collections", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.route("**/api/fastapi/expert-agents", (route) =>
    route.fulfill({ json: [] }),
  );
  const response = await page.goto("/test-rag");
  expect(response?.status()).toBe(200);
  await expect(
    page.getByRole("heading", { name: "Test UDP RAG", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("tab", { name: "Search", exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: "/tmp/retained-test-rag.png", fullPage: true });
});

test("standalone dataset and play pages have their own headers without shared tabs", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.route("**/api/studio/skills**", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.goto("/datasets?search=Support", {
    waitUntil: "domcontentloaded",
  });
  await expect(page).toHaveURL("/datasets?search=Support");
  await expect(
    page.getByRole("heading", { name: "Dataset and experiments", exact: true }),
  ).toBeVisible();
  await expect(page.getByRole("tablist")).toHaveCount(0);
  await expect(
    page.getByRole("link", { name: dataset.name, exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: "/tmp/standalone-datasets.png",
    fullPage: true,
  });
  await page.goto("/eval-new/play", { waitUntil: "domcontentloaded" });
  await expect(page).toHaveURL("/play", { timeout: 20_000 });
  await expect(
    page.getByRole("heading", {
      name: "Chat with coworker skills",
      exact: true,
    }),
  ).toBeVisible();
  await expect(page.getByRole("tablist")).toHaveCount(0);
  await expect(
    page.getByText(
      "Chat with coworker skills in a routing environment or run eval to improve coworker skill quality",
      { exact: true },
    ),
  ).toBeVisible();
  await page.screenshot({ path: "/tmp/standalone-play.png", fullPage: true });
});

test("switches from a direct Questions link to Experiments and supports browser history", async ({
  page,
}) => {
  await page.goto(`${base}/questions`, { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("tab", { name: /Questions/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.getByRole("tab", { name: /Experiments/ }).click();
  await expect(page).toHaveURL(`${base}/experiments`);
  await expect(page.getByRole("tab", { name: /Experiments/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(
    page.getByRole("link", { name: "Support experiment", exact: true }),
  ).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("tab", { name: /Questions/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(
    page.getByText("How do I reset my password?", { exact: true }),
  ).toBeVisible();
  await page.goForward();
  await expect(
    page.getByRole("link", { name: "Support experiment", exact: true }),
  ).toBeVisible();
});

for (const tab of ["experiments", "questions"] as const) {
  test(`${tab} keeps actions visible during DataView loading`, async ({
    page,
  }) => {
    let release!: () => void;
    const pending = new Promise<void>((resolve) => {
      release = resolve;
    });
    await page.route(
      `**/api/studio/eval/datasets/${datasetId}/${tab}?*`,
      async (route) => {
        await pending;
        await route.fulfill({ json: [] });
      },
    );
    try {
      await page.goto(`${base}/${tab}`, { waitUntil: "domcontentloaded" });
      await expect(page.getByRole("progressbar")).toBeVisible();
      await expect(page.getByRole("columnheader").first()).toBeVisible();
      await expect(
        page.getByRole("button", {
          name: tab === "questions" ? "Download questions" : "Download",
          exact: tab !== "questions",
        }),
      ).toHaveAttribute("aria-disabled", "true");
      await expect(
        page.getByRole("button", { name: "New experiment" }),
      ).not.toHaveAttribute("aria-disabled", "true");
      await page.screenshot({
        path: `/tmp/${tab}-dataview-loading.png`,
        fullPage: true,
      });
      release();
      await expect(page.getByRole("progressbar")).toHaveCount(0);
      if (tab === "questions")
        await expect(
          page.getByRole("button", { name: "Upload dataset" }),
        ).toBeVisible();
    } finally {
      release();
    }
  });
}

test("Questions toolbar starts a preselected experiment with keyboard navigation", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${base}/questions`);
  const download = page.getByRole("button", { name: "Download questions" });
  const create = page.getByRole("button", { name: "New experiment" });
  await expect(download).toBeVisible();
  await expect(create).toBeVisible();
  await expect(create).not.toHaveAttribute("aria-disabled", "true");
  const downloadBox = await download.boundingBox();
  const createBox = await create.boundingBox();
  expect(downloadBox).not.toBeNull();
  expect(createBox).not.toBeNull();
  expect(createBox!.x).toBeGreaterThan(downloadBox!.x + downloadBox!.width);
  expect(Math.abs(createBox!.y - downloadBox!.y)).toBeLessThan(2);
  await download.focus();
  await page.keyboard.press("Tab");
  await expect(create).toBeFocused();
  await page.screenshot({
    path: "/tmp/questions-new-experiment.png",
    fullPage: true,
  });
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(
    `/datasets/experiments/new?datasetId=${datasetId}`,
    { timeout: 20_000 },
  );
});

test("experiment list renders inline metrics and deltas without per-row results requests", async ({
  page,
}) => {
  const resultRequests: string[] = [];
  page.on("request", (request) => {
    if (
      /\/eval\/experiments\/[^/]+\/(results|detailed-results)/.test(
        request.url(),
      )
    )
      resultRequests.push(request.url());
  });
  await page.route(
    `**/api/studio/eval/datasets/${datasetId}/experiments?*`,
    (route) =>
      route.fulfill({
        json: [
          {
            id: "inline",
            name: "Inline metrics",
            status: "completed",
            metrics: {
              routing_accuracy: 0.95,
              correctness: 0.9,
              hallucination: 0.95,
            },
            previous_eval_id: "previous",
            delta: {
              routing_accuracy: 0.05,
              correctness: 0,
              hallucination: 0.1,
            },
          },
          {
            id: "legacy",
            name: "Legacy experiment",
            status: "completed",
            metrics: null,
            delta: null,
          },
        ],
      }),
  );
  await page.goto(`${base}/experiments`);
  await expect(
    page.getByRole("link", { name: "Inline metrics", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("+5 pp vs. previous run", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("-10 pp vs. previous run", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Pass", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Legacy experiment" }),
  ).toBeVisible();
  expect(resultRequests).toEqual([]);
});
test("rerun prefills editable agents and metrics in normal creation with a locked dataset", async ({
  page,
}) => {
  await page.route(
    `**/api/studio/eval/datasets/${datasetId}/experiments?*`,
    (route) =>
      route.fulfill({
        json: [
          {
            id: "session-1",
            eval_id: "original-eval",
            name: "Support experiment",
            status: "completed",
          },
        ],
      }),
  );
  let submissions = 0;
  await page.route("**/api/studio/eval/status/original-eval", (route) =>
    route.fulfill({
      json: {
        eval_id: "original-eval",
        status: "completed",
        total: 2,
        completed: 2,
        dataset_id: datasetId,
        eval_type: "routing_quality",
        skill_ids: ["support-agent"],
        skill_names: ["Support"],
      },
    }),
  );
  await page.route("**/api/studio/eval/run-routing", async (route) => {
    submissions += 1;
    expect(route.request().method()).toBe("POST");
    expect(route.request().postDataJSON()).toEqual({
      dataset_id: datasetId,
      eval_type: "routing_quality",
      all_active: true,
      skill_ids: [],
    });
    await route.fulfill({
      json: { eval_id: "rerun-eval", status: "running" },
    });
  });
  await page.route("**/api/studio/eval/status/rerun-eval", (route) =>
    route.fulfill({
      json: {
        eval_id: "rerun-eval",
        status: "running",
        total: 2,
        completed: 0,
      },
    }),
  );
  await page.goto(`${base}/experiments`);
  await expect(
    page.getByRole("button", { name: "Rerun", exact: true }),
  ).toBeEnabled();
  await page.getByRole("button", { name: "Rerun", exact: true }).click();
  await expect(page).toHaveURL(
    `/datasets/experiments/new?datasetId=${datasetId}&rerunEvalId=original-eval`,
  );
  await expect(
    page.getByRole("textbox", { name: "Dataset", exact: true }),
  ).toHaveValue(dataset.name);
  await expect(
    page.getByRole("textbox", { name: "Dataset", exact: true }),
  ).toHaveAttribute("readonly", "");
  await expect(
    page.getByRole("button", { name: "Update dataset" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Start the experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
  expect(submissions).toBe(0);
  await expect(
    page.getByRole("combobox", { name: "Coworker skills to test" }),
  ).toHaveText("Support");
  await expect(
    page.getByRole("combobox", { name: "Evaluation metrics" }),
  ).toHaveText("Routing accuracy, answer correctness, and hallucination");
  await page.route("**/api/studio/skills", (route) =>
    route.fulfill({ json: [] }),
  );
  await page
    .getByRole("button", { name: "Update coworker skills", exact: true })
    .click();
  await page
    .getByRole("checkbox", { name: /Test against all active coworker skills/ })
    .check();
  await page
    .getByRole("button", { name: "Use selected coworker skills" })
    .click();
  await page.getByRole("combobox", { name: "Evaluation metrics" }).click();
  await page
    .getByRole("option", {
      name: "Routing accuracy, answer correctness, and hallucination",
      exact: true,
    })
    .click();
  await page.screenshot({ path: "/tmp/rerun-review.png", fullPage: true });
  await page.setViewportSize({ width: 1024, height: 600 });
  await page
    .getByRole("button", { name: "Start the experiment" })
    .scrollIntoViewIfNeeded();
  await expect(
    page.getByRole("button", { name: "Start the experiment" }),
  ).toBeInViewport();
  await page.screenshot({
    path: "/tmp/rerun-review-short.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Start the experiment" }).click();
  await expect(page).toHaveURL(`${base}/experiments`);
  await expect(
    page.getByRole("button", { name: "New experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: `Experiment started for ${dataset.name}.` }),
  ).toBeVisible();
  expect(submissions).toBe(1);
});
test("experiment load error uses a shared callout with keyboard Retry", async ({
  page,
}) => {
  let fails = true;
  await page.route(
    `**/api/studio/eval/datasets/${datasetId}/experiments?*`,
    (route) =>
      route.fulfill(
        fails
          ? { status: 503, json: { detail: "Unavailable" } }
          : { json: [{ id: "session-1", name: "Recovered experiment" }] },
      ),
  );
  await page.goto(`${base}/experiments`);
  const alert = page
    .getByRole("alert")
    .filter({ hasText: "Unable to load experiments." });
  await expect(alert).toBeVisible({ timeout: 20000 });
  await expect(
    page.getByRole("tab", { name: "Experiments", exact: true }),
  ).toBeVisible();
  await page.screenshot({ path: "/tmp/experiments-error-callout.png" });
  fails = false;
  await alert.getByRole("button", { name: "Retry", exact: true }).focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("tab", { name: "Experiments 1", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Recovered experiment" }),
  ).toBeVisible();
});
for (const count of [0, 125]) {
  test(`experiment tab displays the count badge for ${count}`, async ({
    page,
  }) => {
    await page.route("**/api/studio/eval/datasets?*", (route) =>
      route.fulfill({ json: [{ ...dataset, experiment_count: 0 }] }),
    );
    await page.route(
      `**/api/studio/eval/datasets/${datasetId}/experiments?*`,
      (route) =>
        route.fulfill({
          json: Array.from({ length: count }, (_, index) => ({
            id: `session-${index}`,
            name: `Experiment ${index}`,
          })),
        }),
    );
    await page.goto(`${base}/experiments`);
    await expect(
      page.getByRole("tab", {
        name:
          count > 100
            ? "Experiments 100+"
            : count
              ? `Experiments ${count}`
              : "Experiments",
        exact: true,
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("tab", { name: "Questions 2", exact: true }),
    ).toBeVisible();
    await page.screenshot({ path: `/tmp/dataset-tab-badges-${count}.png` });
  });
}
const dataset = {
  id: datasetId,
  name: "Support golden dataset",
  description: "Customer support routing questions",
  example_count: 2,
  uploaded_by: "builder@okta.com",
  uploaded_at: "2026-09-24T10:00:00Z",
};
const questions = [
  {
    id: "q1",
    inputs: {
      messages: [{ role: "user", content: "How do I reset my password?" }],
    },
    outputs: { expected_answer: "Use the reset link." },
    metadata: { expected_skill: "Support" },
  },
  {
    id: "q2",
    inputs: { input: "Long question ".repeat(60) },
    outputs: { output: "Detailed answer ".repeat(40) },
  },
];

test("running row has a focusable status tooltip and updates on completion", async ({
  page,
}) => {
  let running = true;
  await page.route(
    `**/api/studio/eval/datasets/${datasetId}/experiments?**`,
    (route) =>
      route.fulfill({
        json: [
          {
            id: "session-1",
            name: "Support experiment",
            status: running ? "running" : "completed",
            completed: running ? 1 : 2,
            total: 2,
          },
        ],
      }),
  );
  await page.goto(`${base}/experiments`);
  const row = page.getByRole("row").filter({
    hasText: "Support experiment",
  });
  const target = row
    .getByText("1 of 2 questions", { exact: true })
    .locator("..");
  await target.focus();
  await expect(page.getByRole("tooltip")).toHaveText("Running");
  await expect(
    row.getByRole("progressbar", { includeHidden: true }),
  ).toBeVisible();
  await expect(row.getByRole("progressbar")).toHaveCount(0);
  await page.screenshot({ path: "/tmp/experiment-row-running.png" });
  running = false;
  await expect(
    row.getByRole("progressbar", { includeHidden: true }),
  ).toHaveCount(0, { timeout: 12000 });
  await expect(row.getByText("Fail", { exact: true })).toBeVisible();
});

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
    const path = new URL(route.request().url()).pathname;
    let json: unknown = {};
    if (path === "/api/fastapi/tools") json = [];
    if (path === "/api/auth/session")
      json = {
        user: {
          id: "eval-test",
          name: "Eval Tester",
          email: "eval@example.com",
        },
        expires: "2099-01-01T00:00:00Z",
      };
    if (path === "/api/rbac/access")
      json = {
        isSuperAdmin: true,
        email: "eval@example.com",
        ownership: {},
        policies,
      };
    if (path === "/api/studio/eval/datasets") json = [dataset];
    if (path.endsWith(`/${datasetId}/questions`)) json = questions;
    if (path.endsWith(`/${datasetId}/experiments`))
      json = [
        {
          id: "session-1",
          name: "Support experiment",
          status: "completed",
          total: 2,
          completed: 2,
          start_time: "2026-09-24T11:00:00Z",
          created_by: "builder@okta.com",
          skill_names: ["Support"],
        },
      ];
    if (path.endsWith("/session-1/results"))
      json = {
        total_runs: 1,
        routing_pool: ["Support"],
        metrics: {
          routing_accuracy: 0.5,
          correctness: 0.8,
          hallucination: 0.9,
        },
      };
    if (path.endsWith("/session-1/detailed-results"))
      json = {
        session_id: "session-1",
        total_runs: 1,
        runs: [
          {
            question: "My customer in Singapore needs help",
            expected_skill: "Support",
            routed_skill: "Support",
            match: true,
            agent_answer: "Contact support",
            correctness_score: 0.8,
            hallucination_score: 0.9,
            unsupported_claim_count: 0,
          },
        ],
      };
    await route.fulfill({ json });
  });
});

test("experiment names open API-backed session detail and return to the dataset", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  await page.goto(`${base}/experiments`);
  await page.getByRole("link", { name: "Support experiment" }).click();
  await expect(page).toHaveURL(
    `/datasets/${datasetId}/experiments/session-1?name=Support+experiment`,
  );
  await expect(
    page.getByRole("heading", { name: "Support experiment" }),
  ).toBeVisible();
  await expect(page.getByText(/Illustrative results/)).toHaveCount(0);
  await expect(
    page
      .getByRole("region", { name: "Coworker skill performance" })
      .getByRole("table"),
  ).toBeVisible();
  await page.screenshot({
    path: "/tmp/session-diagnostics.png",
    fullPage: true,
  });
  await expect(page.locator("section > div > header")).toHaveCSS(
    "background-color",
    "rgba(0, 0, 0, 0)",
  );
  await page.getByRole("tab", { name: "Failure modes" }).click();
  await expect(
    page.getByRole("region", { name: "Failure modes" }).getByRole("table"),
  ).toHaveCount(3);
  await page.screenshot({
    path: "/tmp/session-failure-modes.png",
    fullPage: true,
  });
  await page.getByRole("tab", { name: "Question results" }).click();
  await expect(
    page.getByRole("region", { name: "Question results" }).getByRole("table"),
  ).toBeVisible();
  await page
    .getByRole("searchbox", { name: /Search keywords/ })
    .fill("Singapore");
  await expect(
    page
      .getByRole("region", { name: "Question results" })
      .getByRole("table")
      .getByRole("row"),
  ).toHaveCount(2);
  await page.getByRole("button", { name: /My customer in Singapore/ }).click();
  await expect(
    page.getByRole("dialog", { name: "Question detail" }),
  ).toBeVisible();
  const drawer = page.getByRole("dialog", { name: "Question detail" });
  await expect(drawer).toHaveCSS("width", "1200px");
  await expect(drawer).toHaveCSS("right", "0px");
  await expect
    .poll(async () => Math.round((await drawer.boundingBox())!.x))
    .toBe(400);
  await expect(drawer).toHaveAttribute("aria-modal", "true");
  await drawer
    .getByRole("button", { name: "Close", exact: true })
    .first()
    .focus();
  await page.keyboard.press("Shift+Tab");
  await expect(
    drawer.getByRole("button", { name: "Close", exact: true }).last(),
  ).toBeFocused();
  await page.screenshot({
    path: "/tmp/question-detail-drawer.png",
    fullPage: true,
  });
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(
    page.getByRole("button", { name: /My customer in Singapore/ }),
  ).toBeFocused();
  await page.getByRole("searchbox", { name: /Search keywords/ }).fill("");
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download results" }).click();
  expect(await readFile((await (await download).path())!, "utf8")).toContain(
    '"question","expected_skill"',
  );
  await page.addScriptTag({ content: axe.source });
  expect(
    await page.evaluate(async () => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (
        await axe.run(document.querySelector("section[aria-labelledby]")!)
      ).violations.map((violation) => ({
        id: violation.id,
        nodes: violation.nodes.map((node) => node.html),
      }));
    }),
  ).toEqual([]);
  await page.screenshot({
    path: "/tmp/session-experiment-desktop.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 1440, height: 650 });
  await page.evaluate(() => {
    document.documentElement.style.zoom = "1.25";
  });
  await page
    .getByRole("button", { name: "Next page" })
    .scrollIntoViewIfNeeded();
  await expect(
    page.getByRole("button", { name: "Next page" }),
  ).toBeInViewport();
  await page.screenshot({
    path: "/tmp/session-zoom-short.png",
    fullPage: true,
  });
  await page.evaluate(() => {
    document.documentElement.style.zoom = "";
  });
  await page.getByRole("link", { name: "Back to dataset" }).click();
  await expect(page).toHaveURL(`${base}/experiments`);
});

test("diagnostic DataViews show readiness and filter questions from counts", async ({
  page,
}) => {
  const names = [
    "privacy",
    "partner",
    "legal-escalation",
    "product-marketing-ip",
    "sales",
    "public-sector",
  ];
  const runs = names.map((name, index) => ({
    question: `Question for ${name}`,
    expected_skill: name,
    routed_skill: index < 3 ? "" : name,
    routed_skills: index < 3 ? [] : [name],
    match: index >= 3,
    error: index < 3 ? "Timeout" : null,
    correctness_score: index < 3 ? null : 0.92,
    hallucination_score: index < 3 ? null : 0.95,
    is_safety_refusal: false,
    is_retrieval_gap: false,
    hitl_interrupted: false,
    unsupported_claim_count: index < 3 ? null : 0,
  }));
  await page.route(
    "**/api/studio/eval/experiments/session-1/detailed-results?*",
    (route) =>
      route.fulfill({
        json: {
          session_id: "session-1",
          total_runs: 6,
          routing_pool: names,
          runs,
        },
      }),
  );
  await page.route(
    "**/api/studio/eval/experiments/session-1/results",
    (route) =>
      route.fulfill({
        json: {
          total_runs: 6,
          routing_pool: names,
          metrics: {
            routing_accuracy: 0.5,
            correctness: 0.92,
            hallucination: 0.95,
          },
        },
      }),
  );
  await page.setViewportSize({ width: 1700, height: 1200 });
  await page.goto(
    `/datasets/experiments/sessions/session-1?datasetId=${datasetId}`,
  );
  await expect(
    page.getByRole("tab", { name: /Coworker skill performance.*6/ }),
  ).toBeVisible();
  await expect(page.getByText("Meets targets", { exact: true })).toHaveCount(3);
  await expect(
    page.getByText("Not scored · System errors", { exact: true }),
  ).toHaveCount(3);
  await page.screenshot({
    path: "/tmp/diagnostics-agents-dataview.png",
    fullPage: true,
  });
  await page.getByRole("tab", { name: "Failure modes" }).click();
  await expect(
    page.getByRole("button", { name: "View 3 questions: System error" }),
  ).toBeVisible();
  await page.screenshot({
    path: "/tmp/diagnostics-failures-dataview.png",
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "View 3 questions: System error" })
    .click();
  await expect(
    page.getByText("Failure mode: System error", { exact: true }),
  ).toBeVisible();
  const table = page
    .getByRole("region", { name: "Question results" })
    .getByRole("table");
  await expect(table.getByRole("row")).toHaveCount(4);
  await expect(
    table.getByRole("button", { name: "Question for sales" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(table.getByRole("row")).toHaveCount(7);
  await expect(table.getByText("Fail", { exact: true })).toHaveCount(3);
  await expect(table.getByText("Success", { exact: true })).toHaveCount(3);
  await page.screenshot({
    path: "/tmp/question-results-populated.png",
    fullPage: true,
  });
  await page.getByRole("spinbutton", { name: "Rows per page" }).fill("5");
  await page.getByRole("spinbutton", { name: "Rows per page" }).press("Enter");
  await expect(table.getByRole("row")).toHaveCount(6);
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(table.getByRole("row")).toHaveCount(2);
  await expect(
    table.getByRole("button", { name: "Question for public-sector" }),
  ).toBeVisible();
  await page
    .getByRole("searchbox", { name: "Search keywords" })
    .fill("privacy");
  await expect(table.getByRole("row")).toHaveCount(2);
  await expect(
    table.getByRole("button", { name: "Question for privacy" }),
  ).toBeVisible();
  await expect(
    page.getByRole("spinbutton", { name: "Page", exact: true }),
  ).toHaveValue("1");
});

test("diagnostics link agents separately from question counts and mark running metrics provisional", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  let running = true;
  let statusRequests = 0;
  let resultRequests = 0;
  await page.route("**/api/studio/eval/status/eval-1", (route) => {
    statusRequests++;
    return route.fulfill({
      json: {
        eval_id: "eval-1",
        experiment_id: "session-1",
        status: running ? "running" : "completed",
        total: 1,
        completed: running ? 0 : 1,
      },
    });
  });
  await page.route(
    "**/api/studio/eval/experiments/session-1/results",
    (route) => {
      resultRequests++;
      return route.fulfill({
        json: {
          total_runs: 1,
          metrics: {
            routing_accuracy: 0.8,
            correctness: 0.8,
            hallucination: 0.9,
          },
        },
      });
    },
  );
  await page.addInitScript(() =>
    localStorage.removeItem("studio.eval.activeEvalId"),
  );
  await page.route(
    `**/api/studio/eval/datasets/${datasetId}/experiments?**`,
    (route) =>
      route.fulfill({
        json: [
          {
            id: "session-1",
            eval_id: "eval-1",
            name: "Support experiment",
            status: "running",
            skill_ids: ["support-id"],
            skill_names: ["Support"],
          },
        ],
      }),
  );
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(
    `/datasets/experiments/sessions/session-1?datasetId=${datasetId}`,
  );
  const metrics = page.getByRole("region", { name: "Experiment metrics" });
  await expect(metrics.getByText(/In progress · Provisional/)).toHaveCount(5);
  await expect(
    page.getByRole("button", { name: "Rerun", exact: true }),
  ).toBeDisabled();
  const agents = page.getByRole("region", {
    name: "Coworker skill performance",
  });
  await expect(
    agents.getByRole("link", { name: "Support", exact: true }),
  ).toHaveAttribute("href", "/coworker-skills/support-id");
  await page.addScriptTag({ content: axe.source });
  expect(
    await agents.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map(
        (violation) => violation.id,
      );
    }),
  ).toEqual([]);
  await page.screenshot({
    path: "/tmp/diagnostics-provisional.png",
    fullPage: true,
  });
  await agents
    .getByRole("button", { name: "View 1 question for Support" })
    .focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByText("Expected coworker skill: Support", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Question results" }).getByRole("row"),
  ).toHaveCount(2);
  await page
    .getByRole("tab", { name: "Eval diagnostics", exact: true })
    .click();
  await page.getByRole("tab", { name: "Failure modes", exact: true }).click();
  const failures = page.getByRole("region", { name: "Failure modes" });
  await expect(
    failures.getByRole("heading", { name: "Routing accuracy", level: 2 }),
  ).toBeVisible();
  await expect(
    failures.getByRole("heading", {
      name: "Correctness & Hallucination",
      level: 2,
    }),
  ).toBeVisible();
  await expect(failures.getByRole("table")).toHaveCount(3);
  expect(
    await failures.evaluate(async (element) => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (await axe.run(element)).violations.map(
        (violation) => violation.id,
      );
    }),
  ).toEqual([]);
  await page.screenshot({
    path: "/tmp/diagnostics-grouped.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 1024, height: 600 });
  await failures
    .getByRole("heading", { name: "Correctness & Hallucination", level: 2 })
    .scrollIntoViewIfNeeded();
  await page.screenshot({
    path: "/tmp/diagnostics-grouped-short.png",
    fullPage: true,
  });
  running = false;
  await expect(metrics.getByText(/In progress · Provisional/)).toHaveCount(0, {
    timeout: 12000,
  });
  await expect(
    page.getByRole("button", { name: "Rerun", exact: true }),
  ).toBeEnabled();
  expect(statusRequests).toBeGreaterThanOrEqual(2);
  expect(resultRequests).toBeGreaterThanOrEqual(2);
  const requestsAtCompletion = statusRequests;
  await page.clock.install();
  await page.clock.fastForward(10000);
  expect(statusRequests).toBe(requestsAtCompletion);
  expect(errors).toEqual([]);
});

test("agent performance uses the DataView empty state", async ({ page }) => {
  await page.route(
    "**/api/studio/eval/experiments/session-1/detailed-results?*",
    (route) =>
      route.fulfill({
        json: {
          session_id: "session-1",
          total_runs: 1,
          routing_pool: [],
          runs: [{ question: "Question without agent metadata" }],
        },
      }),
  );
  await page.goto(
    `/datasets/experiments/sessions/session-1?datasetId=${datasetId}`,
  );
  const region = page.getByRole("region", {
    name: "Coworker skill performance",
  });
  await expect(
    region.getByRole("heading", {
      name: "No coworker skill information is available.",
    }),
  ).toBeVisible();
  await expect(
    region.getByText(
      "This experiment's results do not include coworker skill information.",
    ),
  ).toBeVisible();
  await page.screenshot({
    path: "/tmp/agent-performance-empty.png",
    fullPage: true,
  });
});

test("session loading uses reduced-motion skeletons and retries failed results", async ({
  page,
}) => {
  let release!: () => void;
  const pending = new Promise<void>((resolve) => {
    release = resolve;
  });
  let fails = true;
  await page.route(
    "**/api/studio/eval/experiments/session-1/detailed-results?*",
    async (route) => {
      await pending;
      await route.fulfill(
        fails
          ? { status: 503, json: { detail: "Unavailable" } }
          : { json: { session_id: "session-1", total_runs: 0, runs: [] } },
      );
    },
  );
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1440, height: 700 });
  await page.goto(
    `/datasets/experiments/sessions/session-1?datasetId=${datasetId}`,
  );
  const skeleton = page.getByRole("status", {
    name: "Loading question results",
  });
  await expect(skeleton).toBeVisible();
  await expect(skeleton.locator(".MuiSkeleton-root").first()).toHaveCSS(
    "animation-name",
    "none",
  );
  await page.screenshot({ path: "/tmp/session-skeleton.png", fullPage: true });
  release();
  const alert = page
    .getByRole("alert")
    .filter({ hasText: "Unable to load question results." });
  await expect(alert).toBeVisible({ timeout: 20000 });
  await page.screenshot({
    path: "/tmp/session-results-error.png",
    fullPage: true,
  });
  fails = false;
  await alert.getByRole("button", { name: "Retry" }).focus();
  await page.keyboard.press("Enter");
  const emptyBanner = page.getByRole("status").filter({
    hasText: "No question results are available for this experiment.",
  });
  await expect(emptyBanner).toBeVisible();
  await page.screenshot({
    path: "/tmp/session-empty-banner-diagnostics.png",
    fullPage: true,
  });
  await page.getByRole("tab", { name: "Question results" }).click();
  await expect(emptyBanner).toBeVisible();
  await page.screenshot({
    path: "/tmp/session-empty-banner-questions.png",
    fullPage: true,
  });
});

test("dataset click opens named tabs, metrics, questions and CSV download", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.goto("/datasets");
  await page.getByRole("link", { name: dataset.name }).click();
  await expect(page).toHaveURL(`${base}/experiments`);
  await expect(
    page.getByRole("heading", { name: dataset.name, level: 1 }),
  ).toBeVisible();
  await expect(
    page.getByRole("cell", { name: "10%", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "New experiment" }),
  ).toBeEnabled();
  await page.addScriptTag({ content: axe.source });
  expect(
    await page.evaluate(async () => {
      const { axe } = window as unknown as { axe: typeof import("axe-core") };
      return (
        await axe.run(document.querySelector("section[aria-labelledby]")!)
      ).violations.map((v) => v.id);
    }),
  ).toEqual([]);
  await page.screenshot({
    path: "/tmp/dataset-details-desktop.png",
    fullPage: true,
  });
  await page.getByRole("tab", { name: "Experiments" }).focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(`${base}/questions`);
  await expect(page.getByRole("table", { name: "Questions" })).toBeVisible();
  await expect(page.getByText("How do I reset my password?")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("tab", { name: /Questions/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download", exact: true }).click();
  const file = await download;
  expect(await readFile((await file.path())!, "utf8")).toContain(
    "input,expected_output,expected_skill",
  );
  await page.setViewportSize({ width: 1024, height: 600 });
  await page.screenshot({
    path: "/tmp/dataset-details-short.png",
    fullPage: true,
  });
  await expect(
    page.getByRole("button", { name: "Download", exact: true }),
  ).toBeInViewport();
  await page.goBack();
  await expect(page).toHaveURL(`${base}/experiments`);
  await page.getByRole("button", { name: "New experiment" }).click();
  await expect(page).toHaveURL(
    `/datasets/experiments/new?datasetId=${datasetId}`,
  );
});

test("permission-aware cancellation shares state across tabs and clears terminal locks", async ({
  page,
}) => {
  let locked = true;
  let status = "running";
  let cancellations = 0;
  let releaseCancel!: () => void;
  const cancelPending = new Promise<void>((resolve) => {
    releaseCancel = resolve;
  });
  await page.route(
    `**/api/studio/eval/datasets/${datasetId}/experiments?**`,
    (route) =>
      route.fulfill({
        json: [
          {
            id: "session-1",
            name: "Support experiment",
            status,
            total: 2,
            completed: 1,
          },
        ],
      }),
  );
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({
      json: [{ ...dataset, active_run: locked ? { eval_id: "job-1" } : null }],
    }),
  );
  await page.route("**/api/studio/eval/status/job-1", (route) =>
    route.fulfill({
      json: {
        eval_id: "job-1",
        experiment_id: "session-1",
        status,
        total: 2,
        completed: 1,
        permissions: { canCancel: true },
      },
    }),
  );
  await page.route("**/api/studio/eval/cancel/job-1", async (route) => {
    cancellations++;
    await cancelPending;
    status = "cancelled";
    await route.fulfill({ json: { status } });
  });
  await page.goto(`${base}/experiments`);
  await expect(
    page.getByText(
      "An experiment is running on Support golden dataset. Other runs on this dataset are unavailable until it finishes.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "New experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
  await expect(
    page.getByRole("button", { name: "Cancel run", exact: true }),
  ).toHaveCount(1);
  const banner = page
    .getByRole("status")
    .filter({ hasText: "An experiment is running on" });
  await expect(banner.getByRole("link", { name: "Cancel run" })).toBeVisible();
  await page.screenshot({
    path: "/tmp/dataset-active-run-banner.png",
    fullPage: true,
  });
  await page
    .getByRole("row")
    .filter({ hasText: "Support experiment" })
    .getByRole("button", { name: "Cancel run" })
    .click();
  await expect(page.getByRole("button", { name: "Cancelling..." })).toHaveCount(
    1,
  );
  for (const button of await page
    .getByRole("button", { name: "Cancelling..." })
    .all())
    await expect(button).toHaveAttribute("aria-disabled", "true");
  expect(cancellations).toBe(1);
  await page.getByRole("tab", { name: /Questions/ }).click();
  await expect(page.getByRole("button", { name: "Cancelling..." })).toHaveCount(
    0,
  );
  await expect(page.getByText("Cancelling...", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "New experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
  releaseCancel();
  await expect(banner).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "New experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
  expect(cancellations).toBe(1);
  locked = false;
  await page.getByRole("tab", { name: /Experiments/ }).click();
  await expect(
    page.getByRole("button", { name: "New experiment" }),
  ).toBeEnabled({ timeout: 10000 });
});

test("an active run on another dataset locks both tabs until it clears", async ({
  page,
}) => {
  let otherLocked = true;
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({
      json: [
        dataset,
        {
          id: "other",
          name: "Other dataset",
          active_run: otherLocked ? { eval_id: "other-job" } : null,
        },
      ],
    }),
  );
  await page.goto(`${base}/experiments`);
  await expect(
    page.getByRole("button", { name: "New experiment", exact: true }),
  ).toHaveAttribute("aria-disabled", "true");
  await page.getByRole("tab", { name: /Questions/ }).click();
  await expect(
    page.getByRole("button", { name: "New experiment", exact: true }),
  ).toHaveAttribute("aria-disabled", "true");
  otherLocked = false;
  await page.getByRole("tab", { name: /Experiments/ }).click();
  await expect(
    page.getByRole("button", { name: "New experiment", exact: true }),
  ).toBeEnabled({ timeout: 10000 });
});

test("read-only users cannot cancel; failed question lookups can retry", async ({
  page,
}) => {
  await page.route("**/api/studio/eval/datasets?*", (route) =>
    route.fulfill({ json: [{ ...dataset, active_run: { eval_id: "job-1" } }] }),
  );
  await page.route("**/api/studio/eval/status/job-1", (route) =>
    route.fulfill({
      json: {
        eval_id: "job-1",
        status: "running",
        total: 2,
        completed: 1,
        permissions: { canCancel: false },
      },
    }),
  );
  let failure = true;
  await page.route("**/api/studio/eval/datasets/*/questions?*", (route) =>
    failure
      ? route.fulfill({ status: 400, json: { detail: "unavailable" } })
      : route.fulfill({ json: questions }),
  );
  await page.goto(`${base}/questions`);
  await expect(page.getByText("Unable to load questions.")).toBeVisible({
    timeout: 15000,
  });
  await expect(page.getByRole("button", { name: "Cancel run" })).toHaveCount(0);
  failure = false;
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.getByRole("table", { name: "Questions" })).toBeVisible();
});

test("unknown tabs are rejected and missing datasets do not fetch experiments", async ({
  page,
}) => {
  await page.goto(`${base}/unknown`);
  await expect(
    page.getByRole("heading", { name: "404", exact: true }),
  ).toBeVisible();
  let experimentRequests = 0;
  page.on("request", (request) => {
    if (request.url().includes("/api/studio/eval/datasets/missing/experiments"))
      experimentRequests++;
  });
  await page.goto("/datasets/missing/questions");
  await expect(page.getByText("Dataset not found.")).toBeVisible();
  expect(experimentRequests).toBe(0);
});
