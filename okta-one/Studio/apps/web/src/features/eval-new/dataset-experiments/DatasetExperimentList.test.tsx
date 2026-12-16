import {
  READY_CORRECTNESS_MIN,
  READY_HALLUCINATION_MAX,
  READY_ROUTING_MIN,
} from "@/features/test/eval-insights";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DatasetExperimentList } from "./DatasetExperimentList";
import { DatasetDetails } from "./DatasetDetails";
import type { DatasetRunState } from "../shared/useDatasetRunState";
import type { ReactNode } from "react";
import userEvent from "@testing-library/user-event";

const mockExperiments = jest.fn();
const mockDatasets = jest.fn();
const mockMetrics = jest.fn();
const mockQuestions = jest.fn();
const mockHistory = jest.fn();
const mockPush = jest.fn();
const mockRunStatus = jest.fn();
const mockAccess = {
  isLoading: false,
  error: null as string | null,
  isSuperAdmin: true,
  hasOwnership: () => false,
  canUsePolicy: () => mockAccess.isSuperAdmin,
};
let mockPathname = "/datasets/id/experiments";
const clients: QueryClient[] = [];
let initialStyles: Set<Element>;
beforeEach(() => {
  initialStyles = new Set(
    document.head.querySelectorAll("style[data-emotion]"),
  );
});
function createTestClient() {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { gcTime: 0 },
    },
  });
  clients.push(client);
  return client;
}
afterEach(() => {
  cleanup();
  clients.splice(0).forEach((client) => client.clear());
  // Odyssey creates a new Emotion cache per mount without disposing its styles.
  document.head.querySelectorAll("style[data-emotion]").forEach((style) => {
    if (!initialStyles.has(style)) style.remove();
  });
});
jest.mock("./UploadDatasetDialog", () => ({
  UploadDatasetDialog: ({
    onUploaded,
  }: {
    onUploaded: (dataset: { id: string; name: string }) => void;
  }) => (
    <button
      onClick={() => onUploaded({ id: "new-dataset", name: "New dataset" })}
    >
      Finish upload
    </button>
  ),
}));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => mockAccess,
}));
jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => new URLSearchParams(),
}));
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      useDatasetExperiments: (...args: unknown[]) => mockExperiments(...args),
      useListDatasets: (...args: unknown[]) => mockDatasets(...args),
      useExperimentMetrics: (...args: unknown[]) => mockMetrics(...args),
      questions: (...args: unknown[]) => mockQuestions(...args),
      fetchDatasetExperiments: (...args: unknown[]) => mockHistory(...args),
      useRunStatus: (...args: unknown[]) => mockRunStatus(...args),
      useExperimentConfiguration: () => ({}),
    },
  },
}));
beforeEach(() => {
  localStorage.clear();
  mockHistory.mockReset();
  mockAccess.isSuperAdmin = true;
  mockAccess.isLoading = false;
  mockRunStatus.mockReset().mockReturnValue({ data: { status: "running" } });
  mockMetrics.mockClear();
  mockPathname = "/datasets/id/experiments";
  mockPush.mockClear();
  mockQuestions.mockReset();
  mockMetrics.mockReturnValue({
    data: {
      metrics: { routing_accuracy: 0.5, correctness: 0.8, hallucination: 0.9 },
    },
  });
  mockExperiments.mockReset().mockReturnValue({ data: [], refetch: jest.fn() });
  mockDatasets.mockReset().mockReturnValue({
    data: [{ id: "id", name: "Dataset", example_count: 5 }],
  });
});
const renderDetail = (datasetId: string, tab: "experiments" | "questions") => {
  const client = createTestClient();
  const view = render(
    <QueryClientProvider client={client}>
      <OdysseyProvider>
        <DatasetDetails
          datasetId={datasetId}
          tab={tab}
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  return { ...view, client };
};

it.each([
  [14, "Questions 14"],
  [0, "Questions"],
  [null, "Questions"],
])("formats the Questions tab count %s as a badge", (count, label) => {
  mockDatasets.mockReturnValue({
    data: [{ id: "id", name: "Dataset", example_count: count }],
  });
  renderDetail("id", "experiments");
  expect(screen.getByRole("tab", { name: label })).toBeVisible();
});

it.each([true, false])(
  "opens a preselected experiment from Questions (empty: %s) with the keyboard",
  async (empty) => {
    mockPathname = "/datasets/id/questions";
    mockQuestions.mockResolvedValue(
      empty ? [] : [{ id: "q", inputs: { question: "Question" } }],
    );
    renderDetail("id", "questions");
    if (empty) await screen.findByRole("button", { name: "Upload dataset" });
    const button = await screen.findByRole("button", {
      name: "New experiment",
    });
    expect(button).not.toHaveAttribute("aria-disabled", "true");
    if (empty)
      expect(
        screen.getByRole("button", { name: "Upload dataset" }),
      ).toBeVisible();
    else
      expect(
        screen.getByRole("button", { name: "Download questions" }),
      ).toBeVisible();
    act(() => button.focus());
    expect(button).toHaveFocus();
    await userEvent.setup().keyboard("{Enter}");
    expect(mockPush).toHaveBeenCalledWith(
      "/datasets/experiments/new?datasetId=id",
    );
  },
);

it.each(["permission", "loading", "active run"])(
  "disables Questions creation for %s",
  async (reason) => {
    mockPathname = "/datasets/id/questions";
    mockQuestions.mockResolvedValue([
      { id: "q", inputs: { question: "Question" } },
    ]);
    if (reason === "permission") mockAccess.isSuperAdmin = false;
    if (reason === "loading") mockAccess.isLoading = true;
    if (reason === "active run")
      mockDatasets.mockReturnValue({
        data: [
          {
            id: "id",
            name: "Dataset",
            active_run: { eval_id: "running-eval" },
          },
        ],
      });
    renderDetail("id", "questions");
    const button = await screen.findByRole("button", {
      name: "New experiment",
    });
    expect(button).toHaveAttribute("aria-disabled", "true");
    fireEvent.click(button);
    expect(mockPush).not.toHaveBeenCalled();
    await screen.findByText("Question");
    expect(screen.getByRole("searchbox")).toBeEnabled();
    expect(
      screen.getByRole("button", { name: "Download questions" }),
    ).not.toHaveAttribute("aria-disabled", "true");
  },
);

it("keeps New experiment and Rerun enabled for an idle dataset while another dataset is running (BTGAI-3800)", async () => {
  mockDatasets.mockReturnValue({
    data: [
      { id: "id", name: "Dataset", example_count: 5 },
      { id: "other", name: "Other", active_run: { eval_id: "other-eval" } },
    ],
  });
  mockExperiments.mockReturnValue({
    data: [{ id: "session", name: "Run", status: "completed", eval_id: "e" }],
  });
  renderDetail("id", "experiments");
  expect(
    await screen.findByRole("button", { name: "New experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
  expect(screen.getByRole("button", { name: "Rerun" })).not.toHaveAttribute(
    "aria-disabled",
    "true",
  );
});

it("uploads a new dataset from the empty Questions state", async () => {
  mockPathname = "/datasets/id/questions";
  mockQuestions.mockResolvedValue([]);
  renderDetail("id", "questions");
  fireEvent.click(
    await screen.findByRole("button", { name: "Upload dataset" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Finish upload" }));
  expect(mockPush).toHaveBeenCalledWith("/datasets/new-dataset/questions");
});

it("shows download progress in the Experiments toolbar button", async () => {
  mockExperiments.mockReturnValue({
    data: [{ id: "run", name: "Run", status: "completed" }],
  });
  let finishDownload!: (questions: unknown[]) => void;
  mockHistory.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finishDownload = resolve;
      }),
  );
  URL.createObjectURL = jest.fn(() => "blob:dataset");
  URL.revokeObjectURL = jest.fn();
  const click = jest
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => undefined);
  try {
    renderDetail("id", "experiments");
    const button = await screen.findByRole("button", { name: "Download" });
    fireEvent.click(button);
    expect(screen.getByRole("status")).toBeVisible();
    await act(async () => finishDownload([]));
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1));
    expect(screen.getByRole("button", { name: "Download" })).toBeEnabled();
  } finally {
    click.mockRestore();
  }
});
const renderList = () => {
  const client = createTestClient();
  return render(
    <OdysseyProvider>
      <DatasetExperimentList datasetId="id" />
    </OdysseyProvider>,
    {
      wrapper: ({ children }: { children: ReactNode }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      ),
    },
  );
};
it("tells the list when this dataset has a live run, which has no session in it yet (BTGAI-3771)", () => {
  mockExperiments.mockReturnValue({ data: [] });
  const client = createTestClient();
  const run = {
    isLocked: true,
    query: { data: { status: "queued" } },
  } as unknown as DatasetRunState;
  render(
    <OdysseyProvider>
      <DatasetExperimentList
        datasetId="id"
        run={run}
      />
    </OdysseyProvider>,
    {
      wrapper: ({ children }: { children: ReactNode }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      ),
    },
  );
  expect(mockExperiments).toHaveBeenLastCalledWith("id", 0, 20, {
    isRunLive: true,
  });
});
it.each([
  ["completed", "eval-1", false],
  ["error", "eval-1", false],
  ["completed", null, true],
])(
  "uses detail Rerun rules for status %s and eval ID %s",
  async (status, evalId, disabled) => {
    mockExperiments.mockReturnValue({
      data: [{ id: "session-1", name: "Run", status, eval_id: evalId }],
    });
    renderList();
    const button = await screen.findByRole("button", { name: "Rerun" });
    if (disabled) {
      expect(button).toHaveAttribute("aria-disabled", "true");
    } else {
      expect(button).not.toHaveAttribute("aria-disabled", "true");
    }
  },
);
it("shows the real backend status for the locked row instead of hardcoding Running", async () => {
  mockDatasets.mockReturnValue({
    data: [
      { id: "id", name: "Dataset", active_run: { eval_id: "active-eval" } },
    ],
  });
  mockExperiments.mockReturnValue({
    data: [
      {
        id: "active",
        name: "Active",
        status: "running",
        eval_id: "active-eval",
      },
    ],
  });
  mockRunStatus.mockReturnValue({
    data: {
      status: "cancelling",
      experiment_id: "active",
      completed: 3,
      total: 10,
    },
  });
  renderDetail("id", "experiments");
  expect(await screen.findByText("Cancelling")).toBeVisible();
  expect(screen.queryByText("Failed")).not.toBeInTheDocument();
});
it("locks other rows while an eval runs and unlocks after terminal status", async () => {
  mockDatasets.mockReturnValue({
    data: [
      { id: "id", name: "Dataset", active_run: { eval_id: "active-eval" } },
    ],
  });
  mockExperiments.mockReturnValue({
    data: [
      {
        id: "active",
        name: "Active",
        status: "running",
        eval_id: "active-eval",
      },
      { id: "past", name: "Past", status: "completed", eval_id: "past-eval" },
    ],
  });
  const view = renderDetail("id", "experiments");
  expect(await screen.findByRole("button", { name: "Rerun" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  expect(mockRunStatus).toHaveBeenCalledWith("active-eval", true);
  mockRunStatus.mockReturnValue({ data: { status: "completed" } });
  mockDatasets.mockReturnValue({
    data: [{ id: "id", name: "Dataset", active_run: null }],
  });
  view.rerender(
    <QueryClientProvider client={view.client}>
      <OdysseyProvider>
        <DatasetDetails
          datasetId="id"
          tab="experiments"
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  await waitFor(() =>
    expect(
      screen.getAllByRole("button", { name: "Rerun" }).at(-1),
    ).not.toHaveAttribute("aria-disabled", "true"),
  );
});

// BTGAI-3911: the pass criteria are part of the subtitle, not behind an information icon.
it("shows the pass criteria in the subtitle as visible text, with no information icon", () => {
  renderList();

  expect(
    screen.getByText(
      "The testing metrics on this dataset are routing accuracy, answer correctness, and hallucination. Pass criteria: routing ≥ 80% · correctness ≥ 80% · hallucination < 20%.",
    ),
  ).toBeVisible();
  expect(screen.queryByRole("img", { name: "Pass criteria" })).toBeNull();
  expect(screen.queryByRole("tooltip")).toBeNull();
});

it("takes the pass criteria from the thresholds the results are judged by", () => {
  renderList();

  const subtitle = screen.getByText(/Pass criteria: routing/).textContent!;
  expect(subtitle).toContain(`routing ≥ ${READY_ROUTING_MIN * 100}%`);
  expect(subtitle).toContain(`correctness ≥ ${READY_CORRECTNESS_MIN * 100}%`);
  expect(subtitle).toContain(
    `hallucination < ${READY_HALLUCINATION_MAX * 100}%`,
  );
});

it("titles the table with a level-4 heading, the page-title size", () => {
  renderList();

  expect(
    screen.getByRole("heading", { level: 4, name: /^Experiments/ }),
  ).toBeInTheDocument();
});

it("paginates five experiments at a time and searches the dataset", async () => {
  mockExperiments.mockReturnValue({
    data: Array.from({ length: 20 }, (_, i) => ({
      id: String(i),
      name: "Experiment " + i,
      status: i === 0 ? "error" : null,
    })),
  });
  renderList();
  expect(await screen.findByRole("table")).toBeVisible();
  expect(await screen.findByText("Failed")).toBeVisible();
  expect(screen.getByRole("link", { name: "Experiment 0" })).toHaveAttribute(
    "href",
    "/datasets/id/experiments/0?name=Experiment+0",
  );
  expect(mockExperiments).toHaveBeenLastCalledWith("id", 0, 20, {
    isRunLive: undefined,
  });
  expect(screen.getByText("Experiment 0")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Next page" }));
  expect(await screen.findByText("Experiment 5")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Previous page" }));
  expect(await screen.findByText("Experiment 0")).toBeVisible();
});
it("announces loading and supports retry after failure", () => {
  mockExperiments.mockReturnValue({ isLoading: true });
  const view = renderList();
  expect(screen.getByRole("progressbar")).toBeVisible();
  const refetch = jest.fn();
  mockExperiments.mockReturnValue({ isError: true, refetch });
  view.rerender(
    <OdysseyProvider>
      <DatasetExperimentList datasetId="id" />
    </OdysseyProvider>,
  );
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Unable to load experiments.",
  );
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  expect(refetch).toHaveBeenCalled();
});
it("keeps experiment toolbar actions visible while loading", async () => {
  mockExperiments.mockReturnValue({ isLoading: true });
  renderDetail("id", "experiments");
  await act(async () => {});
  expect(screen.getByRole("button", { name: "Download" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  expect(
    screen.getByRole("button", { name: "New experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("columnheader", { name: /Experiment/ }),
  ).toBeVisible();
  expect(
    screen.queryByText("No matching experiments."),
  ).not.toBeInTheDocument();
});

it("keeps Questions actions visible until deferred questions finish loading", async () => {
  mockPathname = "/datasets/id/questions";
  let resolve!: (rows: unknown[]) => void;
  mockQuestions.mockReturnValue(
    new Promise((done) => {
      resolve = done;
    }),
  );
  renderDetail("id", "questions");
  expect(
    screen.getByRole("button", { name: "Download questions" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    screen.getByRole("button", { name: "New experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
  expect(screen.getByRole("progressbar")).toBeVisible();
  expect(
    screen.queryByText("No questions in this dataset."),
  ).not.toBeInTheDocument();
  await act(async () =>
    resolve([{ id: "q", inputs: { question: "Loaded question" } }]),
  );
  expect(await screen.findByText("Loaded question")).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Download questions" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("renders dataset details and a return link", () => {
  renderDetail("id", "experiments");
  expect(screen.getByRole("heading", { name: "Dataset" })).toBeVisible();
  expect(
    screen.getByRole("link", { name: "Back to Dataset & Experiments" }),
  ).toHaveAttribute("href", "/datasets");
  expect(mockExperiments).toHaveBeenCalled();
});
it("shows a collapsible description above the dataset metadata", async () => {
  const user = userEvent.setup();
  const description = "Dataset description ".repeat(20).trim();
  mockDatasets.mockReturnValue({
    data: [
      {
        id: "id",
        name: "Dataset",
        description,
        uploaded_by: "owner@example.com",
        example_count: 5,
      },
    ],
  });

  renderDetail("id", "experiments");

  const toggle = screen.getByRole("button", { name: "View more" });
  const metadata = screen.getByText(/Uploaded by owner@example.com/);
  const collapsedDescription = screen.getByText(/Dataset description/, {
    exact: false,
  });
  expect(
    collapsedDescription.compareDocumentPosition(metadata) &
      Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy();
  expect(screen.queryByText(description)).not.toBeInTheDocument();

  await user.click(toggle);

  expect(screen.getByText(description, { exact: false })).toBeVisible();
  expect(screen.getByRole("button", { name: "View less" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
});
it("shows the returned experiment count in the tab, including zero", async () => {
  mockDatasets.mockReturnValue({
    data: [
      { id: "id", name: "Dataset", experiment_count: 0, example_count: 5 },
    ],
  });
  const view = renderDetail("id", "experiments");
  expect(screen.getByRole("tab", { name: "Experiments" })).toBeVisible();
  mockExperiments.mockReturnValue({
    data: [{ id: "one" }, { id: "two" }, { id: "three" }],
  });
  mockDatasets.mockReturnValue({
    data: [
      { id: "id", name: "Dataset", experiment_count: 3, example_count: 5 },
    ],
  });
  view.rerender(
    <QueryClientProvider client={view.client}>
      <OdysseyProvider>
        <DatasetDetails
          datasetId="id"
          tab="experiments"
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  await act(async () => {});
  expect(screen.getByRole("tab", { name: "Experiments 3" })).toBeVisible();
});
it("uses the current experiments URL even when the initial page prop is questions", () => {
  mockPathname = "/datasets/id/experiments";
  renderDetail("id", "questions");
  expect(screen.getByRole("tab", { name: /Experiments/ })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  expect(screen.getByRole("tab", { name: /Questions/ })).toHaveAttribute(
    "aria-selected",
    "false",
  );
  expect(screen.getByRole("heading", { name: /Experiments/ })).toBeVisible();
});

it("switches dataset tabs without requesting a new page", async () => {
  mockQuestions.mockResolvedValue([]);
  const historyPush = jest.spyOn(window.history, "pushState");
  const view = renderDetail("id", "experiments");
  try {
    fireEvent.click(screen.getByRole("tab", { name: /Questions/ }));
    expect(historyPush).toHaveBeenCalledWith(
      null,
      "",
      "/datasets/id/questions",
    );
    mockPathname = "/datasets/id/questions";
    view.rerender(
      <QueryClientProvider client={view.client}>
        <OdysseyProvider>
          <DatasetDetails
            datasetId="id"
            tab="experiments"
          />
        </OdysseyProvider>
      </QueryClientProvider>,
    );
    expect(
      await screen.findByRole("button", { name: "Upload dataset" }),
    ).toBeVisible();

    fireEvent.click(screen.getByRole("tab", { name: /Experiments/ }));
    expect(historyPush).toHaveBeenLastCalledWith(
      null,
      "",
      "/datasets/id/experiments",
    );
    expect(mockPush).not.toHaveBeenCalled();
  } finally {
    historyPush.mockRestore();
  }
});
it("does not request experiments for a missing dataset", () => {
  renderDetail("missing", "experiments");
  expect(screen.getByText("Dataset not found.")).toBeVisible();
  expect(mockExperiments).not.toHaveBeenCalled();
});

it.each([0, 3, 125])(
  "uses the returned batch length %s instead of metadata",
  async (count) => {
    mockDatasets.mockReturnValue({
      data: [{ id: "id", name: "Dataset", experiment_count: 0 }],
    });
    mockExperiments.mockReturnValue({
      data: Array.from({ length: count }, (_, index) => ({
        id: String(index),
      })),
    });
    renderDetail("id", "experiments");
    await act(async () => {});
    expect(
      screen.getByRole("tab", {
        name: count ? `Experiments ${count}` : "Experiments",
      }),
    ).toBeVisible();
  },
);

it("shows the real question count on the tab, not a capped one (BTGAI-3771)", async () => {
  mockDatasets.mockReturnValue({
    data: [{ id: "id", name: "Dataset", example_count: 240 }],
  });
  renderDetail("id", "questions");
  await act(async () => {});
  expect(screen.getByRole("tab", { name: "Questions 240" })).toBeVisible();
});

it("does not show zero when loading experiments fails and keeps Retry inside the alert", () => {
  mockExperiments.mockReturnValue({ isError: true, refetch: jest.fn() });
  renderDetail("id", "experiments");
  expect(screen.getByRole("tab", { name: "Experiments" })).toBeVisible();
  expect(screen.getByRole("alert")).toContainElement(
    screen.getByRole("button", { name: "Retry" }),
  );
});

it("centers missing experiment metadata, status, and metrics", async () => {
  mockExperiments.mockReturnValue({
    data: [{ id: "blank", start_time: "invalid" }],
  });
  mockMetrics.mockReturnValue({ data: { metrics: {} } });
  renderList();
  const placeholders = await screen.findAllByText("-");
  expect(placeholders).toHaveLength(10);
  placeholders.forEach((placeholder) => {
    expect(getComputedStyle(placeholder).textAlign).toBe("center");
  });
});

it("keeps legacy rows available without fetching missing metrics", async () => {
  mockExperiments.mockReturnValue({
    data: [{ id: "session", name: "Run", status: "completed" }],
  });
  renderList();
  expect(await screen.findByText("Run")).toBeVisible();
  expect(screen.queryByText("Loading metrics...")).not.toBeInTheDocument();
  expect(mockMetrics).not.toHaveBeenCalled();
});

it("shows a pass badge only when all three metrics meet their targets", async () => {
  mockMetrics.mockReturnValue({
    data: {
      metrics: {
        routing_accuracy: 0.96,
        correctness: 0.92,
        hallucination: 0.95,
      },
    },
  });
  mockExperiments.mockReturnValue({
    data: [
      {
        id: "session",
        name: "Passing run",
        status: "completed",
        metrics: {
          routing_accuracy: 0.96,
          correctness: 0.92,
          hallucination: 0.95,
        },
      },
    ],
  });
  const view = renderList();
  expect(await screen.findByText("Passed")).toBeVisible();
  expect(screen.getByText("96%")).toBeVisible();
  mockMetrics.mockReturnValue({
    data: {
      metrics: { routing_accuracy: 0.5, correctness: 0.8, hallucination: 0.9 },
    },
  });
  mockExperiments.mockReturnValue({
    data: [
      {
        id: "other",
        name: "Failing run",
        status: "completed",
        metrics: {
          routing_accuracy: 0.5,
          correctness: 0.8,
          hallucination: 0.9,
        },
      },
    ],
  });
  view.rerender(
    <OdysseyProvider>
      <DatasetExperimentList datasetId="id" />
    </OdysseyProvider>,
  );
  expect(await screen.findByText("Failed")).toBeVisible();
});

it("searches experiment names within the dataset", async () => {
  mockExperiments.mockReturnValue({
    data: [
      { id: "alpha", name: "Alpha run", status: "completed" },
      { id: "beta", name: "Beta run", status: "completed" },
    ],
  });
  renderList();
  expect(await screen.findByText("Alpha run")).toBeVisible();
  fireEvent.change(screen.getByRole("searchbox"), {
    target: { value: "Beta" },
  });
  await waitFor(() =>
    expect(screen.queryByText("Alpha run")).not.toBeInTheDocument(),
  );
  expect(screen.getByText("Beta run")).toBeVisible();
});
