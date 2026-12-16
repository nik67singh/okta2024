import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import userEvent from "@testing-library/user-event";
import {
  DatasetExperimentPreviewTable,
  DatasetExperimentCount,
  DatasetNewExperiment,
} from "./DatasetExperimentPreview";
import type { EvalDataset } from "@/lib/studioApi/eval-datasets";

const mockRun = jest.fn();
const mockPush = jest.fn();
const mockCancel = jest.fn();
let mockCanCreate = true;
jest.mock("../shared/useDatasetRunState", () => ({
  useDatasetRunState: (...args: unknown[]) => mockRun(...args),
}));
jest.mock("next/navigation", () => ({ useRouter: () => ({ push: mockPush }) }));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isLoading: false,
    error: null,
    isSuperAdmin: mockCanCreate,
    hasOwnership: () => false,
    canUsePolicy: () => mockCanCreate,
  }),
}));
const dataset: EvalDataset = {
  id: "dataset",
  name: "Support",
  experiment_count: 56,
  experiments: [
    {
      id: "session",
      eval_id: "eval",
      status: "completed",
      skill_ids: ["agent"],
      created_at: "2026-09-27T00:00:00Z",
      metrics: { routing_accuracy: 0.9, correctness: 0.9, hallucination: 0.95 },
    },
  ],
};
let styles: Set<Element>;
beforeEach(() => {
  styles = new Set(document.head.querySelectorAll("style[data-emotion]"));
  jest.clearAllMocks();
  mockCanCreate = true;
  mockRun.mockReturnValue({
    isLocked: false,
    isCancelling: false,
    canCancel: false,
    query: {},
    cancellation: {},
    cancel: mockCancel,
  });
});
afterEach(() => {
  cleanup();
  document.head.querySelectorAll("style[data-emotion]").forEach((style) => {
    if (!styles.has(style)) style.remove();
  });
});
const show = (value = dataset) =>
  render(
    <OdysseyProvider>
      <DatasetExperimentPreviewTable
        dataset={value}
        onRetry={jest.fn()}
        isRefreshing={false}
      />
    </OdysseyProvider>,
  );

it("describes the dotted active-run indicator on keyboard focus", async () => {
  const user = userEvent.setup();
  mockRun.mockReturnValue({ isLocked: true });
  render(
    <OdysseyProvider>
      <DatasetExperimentCount dataset={dataset} />
    </OdysseyProvider>,
  );
  const indicator = screen.getByRole("status", {
    name: "An experiment is running on Support",
  });
  expect(indicator).toHaveAttribute("tabindex", "0");
  await user.tab();
  expect(indicator).toHaveFocus();
  expect(await screen.findByRole("tooltip")).toHaveTextContent(
    "An experiment is running on Support",
  );
  expect(indicator).toHaveAttribute("aria-describedby");
});

it("renders embedded scores, identifiers, dates, count links and full-history navigation", async () => {
  show();
  expect(await screen.findByRole("link", { name: "session" })).toHaveAttribute(
    "href",
    "/datasets/dataset/experiments/session",
  );
  expect(
    screen.getByRole("link", { name: /^1 coworker skill/ }),
  ).toHaveAttribute("href", "/datasets/dataset/experiments/session");
  // The link stays inside Studio, so it opens in the same tab and has no external-link icon
  // (Odyssey adds that icon to any link that opens in a new tab).
  const agentsLink = screen.getByRole("link", { name: /^1 coworker skill/ });
  expect(agentsLink).not.toHaveAttribute("target");
  expect(agentsLink.querySelector("svg")).toBeNull();
  expect(screen.getByText("Passed")).toBeVisible();
  const latestMessage = screen.getByText("Showing 1 latest of 56 experiments");
  const viewAllLink = screen.getByRole("link", {
    name: "View all experiments",
  });
  expect(latestMessage).toBeVisible();
  expect(viewAllLink.parentElement).toBe(latestMessage.parentElement);
  expect(viewAllLink).toHaveAttribute("href", "/datasets/dataset/experiments");
  fireEvent.click(screen.getByRole("button", { name: "Rerun" }));
  expect(mockPush).toHaveBeenCalledWith(
    "/datasets/experiments/new?datasetId=dataset&rerunEvalId=eval",
  );
});

it("uses the backend name without changing the experiment destination", async () => {
  show({
    ...dataset,
    experiments: [
      { ...dataset.experiments![0], name: "routing-eval-Dex_Info-1790459582" },
    ],
  });
  expect(
    await screen.findByRole("link", {
      name: "routing-eval-Dex_Info-1790459582",
    }),
  ).toHaveAttribute("href", "/datasets/dataset/experiments/session");
  expect(
    screen.queryByRole("link", { name: "session" }),
  ).not.toBeInTheDocument();
});

it("shows the backend name without a link until the session ID exists", async () => {
  show({
    ...dataset,
    experiments: [{ id: null, eval_id: "job", name: "Pending experiment" }],
  });
  expect(await screen.findByText("Pending experiment")).toBeVisible();
  expect(
    screen.queryByRole("link", { name: "Pending experiment" }),
  ).not.toBeInTheDocument();
});
it("caps the preview at five without using its length as the dataset total", async () => {
  show({
    ...dataset,
    experiments: Array.from({ length: 6 }, (_, index) => ({
      id: `session-${index}`,
      eval_id: `job-${index}`,
    })),
  });
  expect(await screen.findByRole("link", { name: "session-4" })).toBeVisible();
  expect(
    screen.queryByRole("link", { name: "session-5" }),
  ).not.toBeInTheDocument();
  expect(screen.getByText("Showing 5 latest of 56 experiments")).toBeVisible();
});
it("does not invent links or pass/fail scores for a pending session", async () => {
  show({
    ...dataset,
    experiments: [{ id: null, eval_id: "pending", status: "completed" }],
  });
  expect(await screen.findByText("pending")).toBeVisible();
  expect(
    screen.queryByRole("link", { name: "pending" }),
  ).not.toBeInTheDocument();
  expect(screen.queryByText("Passed")).not.toBeInTheDocument();
  expect(screen.queryByText("Failed")).not.toBeInTheDocument();
});
it.each([undefined, null])(
  "shows unavailable, not empty, when previews are %s",
  (experiments) => {
    show({ ...dataset, experiments });
    expect(
      screen.getByText("Experiment previews are unavailable for this dataset."),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Retry" })).toBeEnabled();
    expect(screen.queryByText(/Showing 0 latest/)).not.toBeInTheDocument();
  },
);
it("shows a real empty state for an empty preview", async () => {
  show({ ...dataset, experiments: [], experiment_count: 0 });
  expect(
    await screen.findByRole("heading", {
      name: "No experiments have been run on this dataset.",
    }),
  ).toBeVisible();
});
it("cancels only the matching active evaluation and disables other reruns", async () => {
  mockRun.mockReturnValue({
    evalId: "eval",
    isLocked: true,
    canCancel: true,
    query: { data: { status: "running", completed: 2, total: 10 } },
    cancellation: {},
    cancel: mockCancel,
  });
  show({
    ...dataset,
    experiments: [
      ...dataset.experiments!,
      { id: "other", eval_id: "other-eval" },
    ],
  });
  fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
  expect(mockCancel).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("button", { name: "Rerun" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
});
it("honors creation permissions and uses the server's total", () => {
  render(
    <OdysseyProvider>
      <DatasetExperimentCount dataset={dataset} />
      <DatasetNewExperiment
        dataset={dataset}
        canCreate={false}
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("56")).toBeVisible();
  expect(
    screen.getByRole("link", { name: "New experiment for Support" }),
  ).toHaveAttribute("aria-disabled", "true");
});
it("keeps New experiment enabled for an idle dataset while another dataset's run is active (BTGAI-3800)", () => {
  // mockRun's default (set in beforeEach) is isLocked: false — this dataset's
  // own lock state, independent of any other dataset's. There is no longer a
  // way to inject a global "something else is running" signal; a dataset
  // only disables its own controls on its own lock.
  render(
    <OdysseyProvider>
      <DatasetNewExperiment
        dataset={dataset}
        canCreate
      />
    </OdysseyProvider>,
  );
  expect(
    screen.getByRole("link", { name: "New experiment for Support" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});
it("still shows an enabled Cancel for a dataset's own active run", () => {
  mockRun.mockReturnValue({
    isLocked: true,
    isCancelling: false,
    canCancel: true,
    query: {},
    cancellation: {},
    cancel: mockCancel,
  });
  render(
    <OdysseyProvider>
      <DatasetNewExperiment
        dataset={dataset}
        canCreate
      />
    </OdysseyProvider>,
  );
  expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled();
});
it("keeps Rerun enabled for an idle dataset's own experiments regardless of other datasets (BTGAI-3800)", async () => {
  render(
    <OdysseyProvider>
      <DatasetExperimentPreviewTable
        dataset={dataset}
        onRetry={jest.fn()}
        isRefreshing={false}
      />
    </OdysseyProvider>,
  );
  expect(
    await screen.findByRole("button", { name: "Rerun" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});
it("hides unauthorized cancel and keeps failure retry in the common banner", async () => {
  const refetch = jest.fn();
  mockRun.mockReturnValue({
    evalId: "eval",
    isLocked: true,
    canCancel: false,
    query: { isError: true, refetch },
    cancellation: {},
  });
  show();
  await screen.findByRole("link", { name: "session" });
  expect(
    screen.queryByRole("button", { name: "Cancel" }),
  ).not.toBeInTheDocument();
  fireEvent.click(
    within(screen.getByRole("alert")).getByRole("button", { name: "Retry" }),
  );
  expect(refetch).toHaveBeenCalledTimes(1);
});
