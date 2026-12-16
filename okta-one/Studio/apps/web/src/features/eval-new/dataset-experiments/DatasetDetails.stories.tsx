import type { Meta, StoryObj } from "@storybook/nextjs";
import { http, HttpResponse, delay } from "msw";
import { expect, userEvent, waitFor, within } from "storybook/test";
import { DatasetDetails } from "./DatasetDetails";
import { dataset } from "../../../../.storybook/fixtures";
const meta = {
  title: "Studio/Datasets/Details",
  component: DatasetDetails,
  args: { datasetId: dataset.id, tab: "experiments" },
  parameters: {
    a11y: { test: "error" },
    nextjs: { navigation: { pathname: `/datasets/${dataset.id}/experiments` } },
  },
} satisfies Meta<typeof DatasetDetails>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Experiments: Story = {};
export const Questions: Story = {
  args: { tab: "questions" },
  parameters: {
    nextjs: { navigation: { pathname: `/datasets/${dataset.id}/questions` } },
  },
};
export const LongDescription: Story = {
  parameters: {
    msw: {
      handlers: {
        datasets: [
          http.get("/api/studio/eval/datasets", () =>
            HttpResponse.json([
              {
                ...dataset,
                description:
                  "POPS HR support golden dataset. 90 examples: 63 curated from the existing semantic regression dataset with corrections applied, three removed, and 27 new examples added in July. This longer description verifies that dataset context stays readable while preserving access to every detail through the expansion control.",
              },
            ]),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const viewMore = await canvas.findByRole("button", { name: "View more" });
    await expect(viewMore).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(viewMore);
    const viewLess = canvas.getByRole("button", { name: "View less" });
    await expect(viewLess).toHaveAttribute("aria-expanded", "true");
    await userEvent.click(viewLess);
    await expect(
      canvas.getByRole("button", { name: "View more" }),
    ).toHaveAttribute("aria-expanded", "false");
  },
};
export const Loading: Story = {
  parameters: {
    msw: {
      handlers: {
        experiments: [
          http.get("/api/studio/eval/datasets/:id/experiments", async () => {
            await delay("infinite");
            return HttpResponse.json([]);
          }),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByRole("button", { name: "New experiment" }),
    ).toBeEnabled();
    await expect(
      canvas.getByRole("button", { name: "Download" }),
    ).toBeDisabled();
  },
};
export const Empty: Story = {
  parameters: {
    msw: {
      handlers: {
        experiments: [
          http.get("/api/studio/eval/datasets/:id/experiments", () =>
            HttpResponse.json([]),
          ),
        ],
      },
    },
  },
};
export const ApiError: Story = {
  parameters: {
    msw: {
      handlers: {
        experiments: [
          http.get("/api/studio/eval/datasets/:id/experiments", () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
          ),
        ],
      },
    },
  },
};
export const ActiveRun: Story = {
  parameters: {
    msw: {
      handlers: {
        datasets: [
          http.get("/api/studio/eval/datasets", () =>
            HttpResponse.json([
              { ...dataset, active_run: { eval_id: "run-1" } },
            ]),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByRole("link", { name: "Cancel run" }),
    ).toBeVisible();
    await expect(
      canvas.getByRole("button", { name: "New experiment" }),
    ).toBeDisabled();
  },
};
export const Retry: Story = {
  parameters: {
    msw: {
      handlers: {
        experiments: [
          http.get(
            "/api/studio/eval/datasets/:id/experiments",
            () => HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
            { once: true },
          ),
          http.get("/api/studio/eval/datasets/:id/experiments", () =>
            HttpResponse.json(dataset.experiments),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole("button", { name: "Retry" }));
    await expect(
      await canvas.findByRole("link", { name: dataset.experiments![0].name! }),
    ).toBeVisible();
  },
};
// BTGAI-3912: long values stay on one line and are cut off with an ellipsis, with the whole value
// on hover. A cell that wraps makes rows tall and uneven; a clipped one must still be readable.
// Number of lines a cell's text actually occupies. Box height over line height would misread
// padded pills and buttons as two lines, so count the distinct line positions of the text itself.
const textLineCount = (element: Element) => {
  const tops = new Set<number>();
  const walker = element.ownerDocument.createTreeWalker(
    element,
    NodeFilter.SHOW_TEXT,
  );
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.textContent?.trim()) continue;
    const range = element.ownerDocument.createRange();
    range.selectNodeContents(node);
    for (const rect of Array.from(range.getClientRects()))
      tops.add(Math.round(rect.top / 4));
  }
  return tops.size;
};
const longName =
  "Employee-support-routing-evaluation-with-a-long-descriptive-name-for-layout-validation-run-2";
const longCreator =
  "someone.with.a.very.long.email.address@subdomain.example.test";
export const LongContent: Story = {
  parameters: {
    msw: {
      handlers: {
        experiments: [
          http.get("/api/studio/eval/datasets/:id/experiments", () =>
            HttpResponse.json([
              {
                ...dataset.experiments![0],
                name: longName,
                created_by: longCreator,
              },
            ]),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const link = await canvas.findByRole("link", { name: longName });
    const row = link.closest("tr")!;
    // Every cell of the row is a single line, however long its text.
    for (const cell of Array.from(row.querySelectorAll("td"))) {
      await expect(textLineCount(cell)).toBeLessThanOrEqual(1);
    }
    // The name is cut off, not wrapped, and its full text is still in the DOM.
    const trigger = link.closest("div")!;
    await expect(trigger.scrollWidth).toBeGreaterThan(trigger.clientWidth);
    // The experiment-name column is wider than a plain column.
    const headers = Array.from(row.closest("table")!.querySelectorAll("th"));
    const widthOf = (name: RegExp) =>
      headers
        .find((h) => name.test(h.textContent ?? ""))!
        .getBoundingClientRect().width;
    await expect(widthOf(/^Experiment/i)).toBeGreaterThan(widthOf(/^Run by/i));
  },
};
// BTGAI-3912: the expanded row shows the values the table cuts off, in full, and it opens from the
// keyboard. Hover alone is not enough: it does not work on a touch screen.
export const ExpandedExperiment: Story = {
  parameters: LongContent.parameters,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const link = await canvas.findByRole("link", { name: longName });
    const row = link.closest("tr")!;
    const toggle = within(row).getByRole("button", { name: /expand/i });
    // Collapsed: nothing of the detail is on the page yet.
    await expect(
      canvas.queryByText(longCreator, { selector: "dd" }),
    ).toBeNull();
    toggle.focus();
    await userEvent.keyboard("{Enter}");
    // Opened with the keyboard, the whole name and creator are there to read.
    await expect(
      await canvas.findByText(longName, { selector: "dd" }),
    ).toBeVisible();
    await expect(
      canvas.getByText(longCreator, { selector: "dd" }),
    ).toBeVisible();
    await expect(
      canvas.getByText(
        "Routing accuracy, answer correctness, and hallucination",
        {
          selector: "dd",
        },
      ),
    ).toBeVisible();
    // Columns still line up under their headers with the row open.
    const table = row.closest("table")!;
    const headers = Array.from(table.querySelectorAll("thead th"));
    const cells = Array.from(row.children);
    for (const [i, header] of headers.entries()) {
      await expect(
        Math.abs(
          header.getBoundingClientRect().left -
            cells[i].getBoundingClientRect().left,
        ),
      ).toBeLessThanOrEqual(1);
    }
    await userEvent.keyboard("{Enter}");
    // The panel animates closed, so it leaves the page a moment after the key press.
    await waitFor(() =>
      expect(canvas.queryByText(longCreator, { selector: "dd" })).toBeNull(),
    );
  },
};
// BTGAI-3911: the table title is the page-title size on both tabs, and the pass criteria are part of
// the subtitle as text, not behind an information icon. The tab comes from the route, so each tab
// is its own story.
const fontSizeOf = (element: Element) =>
  parseFloat(getComputedStyle(element).fontSize);
export const TableTitlesMatchThePageTitle: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const pageTitle = await canvas.findByRole("heading", {
      name: dataset.name!,
    });
    const experiments = await canvas.findByRole("heading", {
      name: /^Experiments \(/,
    });
    await expect(fontSizeOf(experiments)).toBeLessThanOrEqual(
      fontSizeOf(pageTitle),
    );
    // The criteria read as part of the subtitle, with nothing to hover.
    await expect(
      canvas.getByText(
        /answer correctness, and hallucination\. Pass criteria: routing ≥ 80%/,
      ),
    ).toBeVisible();
    await expect(
      canvas.queryByRole("img", { name: "Pass criteria" }),
    ).toBeNull();
  },
};
export const QuestionsTitleMatchesThePageTitle: Story = {
  ...Questions,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const pageTitle = await canvas.findByRole("heading", {
      name: dataset.name!,
    });
    const questions = await canvas.findByRole("heading", {
      name: /^Questions \(/,
    });
    await expect(fontSizeOf(questions)).toBeLessThanOrEqual(
      fontSizeOf(pageTitle),
    );
    // Same heading level as the Experiments title (a level 4), which is what gives the two tabs
    // the same size. The Experiments tab is a separate route, so the level is the shared fact.
    await expect(questions.tagName).toBe("H4");
  },
};
