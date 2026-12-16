import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within, waitFor } from "storybook/test";
import { getRouter } from "@storybook/nextjs/navigation.mock";
import { http, HttpResponse, delay } from "msw";
import { DatasetExperiments } from "./DatasetExperiments";
import { datasets } from "../../../../tests/fixtures/studio-features";
import { Cancelled, Completed } from "./DatasetActiveRun.stories";
const meta = {
  title: "Studio/Datasets/Listing",
  component: DatasetExperiments,
  parameters: {
    a11y: { test: "error" },
    nextjs: { navigation: { pathname: "/datasets" } },
    msw: {
      handlers: {
        datasets: [
          http.get("/api/studio/eval/datasets", () =>
            HttpResponse.json(datasets),
          ),
        ],
        // Connected, so the page's auto-connect does not redirect the frame.
        oktaOne: [
          http.get("/api/okta-one/auth/me", () =>
            HttpResponse.json({ user: { email: "storybook@okta.com" } }),
          ),
        ],
      },
    },
  },
} satisfies Meta<typeof DatasetExperiments>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Populated: Story = {};
export const Loading: Story = {
  parameters: {
    msw: {
      handlers: {
        datasets: [
          http.get("/api/studio/eval/datasets", async () => {
            await delay("infinite");
            return HttpResponse.json([]);
          }),
        ],
      },
    },
  },
};
export const Empty: Story = {
  parameters: {
    msw: {
      handlers: {
        datasets: [
          http.get("/api/studio/eval/datasets", () => HttpResponse.json([])),
        ],
      },
    },
  },
};
export const ApiError: Story = {
  parameters: {
    msw: {
      handlers: {
        datasets: [
          http.get("/api/studio/eval/datasets", () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
          ),
        ],
      },
    },
  },
};
export const Retry: Story = {
  parameters: {
    msw: {
      handlers: {
        datasets: [
          http.get(
            "/api/studio/eval/datasets",
            () => HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
            { once: true },
          ),
          http.get("/api/studio/eval/datasets", () =>
            HttpResponse.json(datasets),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("button", { name: /Retry/i }),
    );
    await expect(
      await canvas.findByRole("link", { name: datasets[0].name! }),
    ).toBeVisible();
  },
};
export const Navigation: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByRole("link", { name: datasets[0].name! }),
    ).toHaveAttribute("href", `/datasets/${datasets[0].id}/experiments`);
    await userEvent.click(
      canvas.getAllByRole("button", { name: "New experiment" })[0],
    );
    await waitFor(() =>
      expect(getRouter().push).toHaveBeenCalledWith(
        "/datasets/experiments/new",
      ),
    );
  },
};
export const Expanded: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const row = await canvas.findByRole("row", {
      name: new RegExp(datasets[0].name!),
    });
    await userEvent.click(within(row).getByRole("button", { name: /expand/i }));
    await expect(
      await canvas.findByRole("link", {
        name: datasets[0].experiments![0].name!,
      }),
    ).toBeVisible();
  },
};
export const UnavailablePreviews: Story = {
  ...Expanded,
  parameters: {
    msw: {
      handlers: {
        datasets: [
          http.get("/api/studio/eval/datasets", () =>
            HttpResponse.json([{ ...datasets[0], experiments: undefined }]),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const row = await canvas.findByRole("row", {
      name: new RegExp(datasets[0].name!),
    });
    await userEvent.click(within(row).getByRole("button", { name: /expand/i }));
    await expect(
      await canvas.findByRole("button", { name: /Retry/i }),
    ).toBeVisible();
  },
};
export const MultipleRuns: Story = {
  parameters: {
    msw: {
      handlers: {
        datasets: [
          http.get("/api/studio/eval/datasets", () =>
            HttpResponse.json(
              datasets.map((item, index) =>
                index < 2
                  ? { ...item, active_run: { eval_id: `run-${index}` } }
                  : item,
              ),
            ),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const first = await canvas.findByRole("row", {
      name: new RegExp(datasets[0].name!),
    });
    await expect(
      await within(first).findByRole("button", { name: "Cancel" }),
    ).toBeEnabled();
    const other = canvas.getByRole("row", {
      name: new RegExp(datasets[2].name!),
    });
    await expect(
      within(other).getByRole("link", { name: /New experiment/ }),
    ).toBeEnabled();
    await userEvent.click(canvas.getByRole("button", { name: /View more/ }));
    await expect(
      canvas.getByRole("button", { name: /View less/ }),
    ).toBeVisible();
  },
};
export const Restricted: Story = {
  parameters: {
    msw: {
      handlers: {
        access: [
          http.get("/api/rbac/access", () =>
            HttpResponse.json({
              isSuperAdmin: false,
              email: "viewer@example.test",
              ownership: {},
            }),
          ),
        ],
      },
    },
  },
};

const runningDatasetHandler = http.get("/api/studio/eval/datasets", () =>
  HttpResponse.json([{ ...datasets[0], active_run: { eval_id: "job-0" } }]),
);
const cancellationMocks = Cancelled.parameters?.msw;
const completionMocks = Completed.parameters?.msw;
export const Cancellation: Story = {
  parameters: {
    msw: {
      handlers: {
        ...(!Array.isArray(cancellationMocks)
          ? cancellationMocks?.handlers
          : {}),
        datasets: [runningDatasetHandler],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("link", { name: "Cancel run" }),
    );
    await expect(await canvas.findByText(/Run canceled/)).toBeVisible();
    await expect(
      canvas.getAllByRole("button", { name: "New experiment" })[0],
    ).toBeEnabled();
  },
};
export const Completion: Story = {
  parameters: {
    msw: {
      handlers: {
        ...(!Array.isArray(completionMocks) ? completionMocks?.handlers : {}),
        datasets: [runningDatasetHandler],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await expect(
      await page.findByText(/Results are ready/, {}, { timeout: 10000 }),
    ).toBeVisible();
  },
};
// BTGAI-3647: on a laptop-width screen the table is wider than the page, so the actions column
// has to stay pinned to the right edge. "Reachable" is checked against the window, not whether
// the element exists, because a button scrolled off to the right still exists and still renders.
const isInsideWindow = (element: Element) => {
  const { left, right } = element.getBoundingClientRect();
  return left >= 0 && right <= element.ownerDocument.defaultView!.innerWidth;
};
// Every header cell must sit directly above the cells under it. Odyssey's row-actions column used
// to be a different width in the header than in the body, which shifted every column before it.
const misalignedColumns = (table: Element) => {
  const headers = Array.from(
    table.querySelectorAll("thead tr:first-child > *"),
  );
  const cells = Array.from(table.querySelectorAll("tbody tr:first-child > *"));
  return headers.filter(
    (header, index) =>
      Math.abs(
        header.getBoundingClientRect().left -
          cells[index].getBoundingClientRect().left,
      ) > 1,
  ).length;
};
// A pinned header must paint itself: other headings scroll behind it. Odyssey currently colours
// header cells through a `.MuiTableHead-root` descendant rule that wins over the transparent
// background ListingDataViewTable sets, purely by specificity. This reads the pinned cell's colour
// with and without that rule; they must match, or a library change would show headings through it.
const pinnedHeaderBackgrounds = (table: Element) => {
  const head = table.querySelector("thead")!;
  const pinned = Array.from(head.querySelectorAll("th")).find(
    (cell) => getComputedStyle(cell).position === "sticky",
  )!;
  const withLibraryRule = getComputedStyle(pinned).backgroundColor;
  head.classList.remove("MuiTableHead-root");
  try {
    return [withLibraryRule, getComputedStyle(pinned).backgroundColor];
  } finally {
    head.classList.add("MuiTableHead-root");
  }
};
export const ActionsStayVisibleOnLaptopWidth: Story = {
  globals: { viewport: { value: "laptop", isRotated: false } },
  parameters: {
    viewport: {
      options: {
        laptop: {
          name: "Laptop",
          styles: { width: "1280px", height: "800px" },
          type: "desktop",
        },
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const row = await canvas.findByRole("row", {
      name: new RegExp(datasets[0].name!),
    });
    // The page subtitle stays on one line instead of wrapping at the template's 55ch cap.
    const subtitle = canvas.getByText(/^Chat with coworker skills/);
    const lineHeight = parseFloat(getComputedStyle(subtitle).lineHeight);
    await expect(
      Math.round(subtitle.getBoundingClientRect().height / lineHeight),
    ).toBe(1);
    const action = within(row).getByRole("link", { name: /new experiment/i });
    await expect(isInsideWindow(action)).toBe(true);
    // Scroll the table all the way right and back: the action must not move out of reach.
    const scroller = canvasElement.querySelector(".MuiTableContainer-root")!;
    await expect(misalignedColumns(scroller)).toBe(0);
    const [withRule, withoutRule] = pinnedHeaderBackgrounds(scroller);
    await expect(withoutRule).toBe(withRule);
    scroller.scrollLeft = scroller.scrollWidth;
    await expect(isInsideWindow(action)).toBe(true);
    scroller.scrollLeft = 0;
    await expect(isInsideWindow(action)).toBe(true);
    await userEvent.click(within(row).getByRole("button", { name: /expand/i }));
    const rerun = await canvas.findByRole("button", { name: "Rerun" });
    await expect(isInsideWindow(rerun)).toBe(true);
  },
};
