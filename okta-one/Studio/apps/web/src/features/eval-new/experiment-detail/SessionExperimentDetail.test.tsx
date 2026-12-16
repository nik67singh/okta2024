import { fireEvent, render, screen, within } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { SessionExperimentDetail } from "./SessionExperimentDetail";

const mockSummary = jest.fn();
const mockDetails = jest.fn();
const mockMetadata = jest.fn();
const mockRetry = jest.fn();
const mockStatus = jest.fn();
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isSuperAdmin: true,
    isLoading: false,
    error: null,
  }),
}));
jest.mock("./RerunExperimentButton", () => ({
  RerunExperimentButton: () => <button disabled>Rerun</button>,
}));
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      useExperimentMetadata: (...args: unknown[]) => mockMetadata(...args),
      useExperimentMetrics: (...args: unknown[]) => mockSummary(...args),
      useExperimentDetails: (...args: unknown[]) => mockDetails(...args),
      useRunStatus: (...args: unknown[]) => mockStatus(...args),
    },
  },
}));
const ready = {
  isLoading: false,
  isError: false,
  isFetching: false,
  refetch: mockRetry,
};
beforeEach(() => {
  jest.clearAllMocks();
  localStorage.clear();
  mockStatus.mockReturnValue({ ...ready });
  mockMetadata.mockReturnValue({
    ...ready,
    data: {
      name: "Actual API name",
      created_by: "builder@okta.com",
      status: "completed",
    },
  });
  mockSummary.mockReturnValue({
    ...ready,
    data: {
      total_runs: 2,
      routing_pool: ["Support"],
      metrics: { routing_accuracy: 0.5, correctness: 0.9, hallucination: 0.8 },
    },
  });
  mockDetails.mockReturnValue({
    ...ready,
    data: {
      runs: [
        {
          question: "Reset password",
          expected_skill: "Support",
          routed_skill: "Support",
          match: true,
          correctness_score: 0.9,
          hallucination_score: 0.8,
          unsupported_claim_count: 0,
          agent_answer: "Use reset",
        },
        {
          question: "Account help",
          expected_skill: "Support",
          error: "Timeout",
        },
      ],
    },
  });
});
const renderDetail = () =>
  render(
    <OdysseyProvider>
      <SessionExperimentDetail
        sessionId="session-1"
        datasetId="dataset-1"
        name="URL name"
      />
    </OdysseyProvider>,
  );

it("uses API metadata and scores rather than dummy values", () => {
  renderDetail();
  expect(
    screen.getByRole("heading", { name: "Actual API name" }),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: "Back to dataset" })).toHaveAttribute(
    "href",
    "/datasets/dataset-1/experiments",
  );
  expect(
    screen.getByText(
      "Run by builder@okta.com · 1 coworker skill · 2 questions",
    ),
  ).toBeVisible();
  const metrics = screen.getByRole("region", { name: "Experiment metrics" });
  expect(within(metrics).getByText("20%")).toBeVisible();
  expect(screen.queryByText(/Illustrative results/)).not.toBeInTheDocument();
  expect(mockDetails).toHaveBeenCalledWith("session-1", false);
});
it("exposes the configured-agents hint through a single keyboard-focusable tooltip trigger", () => {
  mockSummary.mockReturnValue({
    ...ready,
    data: {
      total_runs: 2,
      routing_pool: ["Support", "Billing"],
      metrics: { routing_accuracy: 0.5, correctness: 0.9, hallucination: 0.8 },
    },
  });
  renderDetail();
  const metrics = screen.getByRole("region", { name: "Experiment metrics" });
  const focusable = within(metrics).getAllByText((_, element) =>
    Boolean(element && element.tabIndex === 0),
  );
  expect(focusable).toHaveLength(1);
});
it("shows skeletons instead of several progress spinners", () => {
  mockSummary.mockReturnValue({ ...ready, isLoading: true });
  mockDetails.mockReturnValue({ ...ready, isLoading: true });
  renderDetail();
  expect(
    screen.getByRole("status", { name: "Loading question results" }),
  ).toBeVisible();
  expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
});
it("keeps diagnostics available if summary metrics fail and retries", () => {
  mockSummary.mockReturnValue({ ...ready, isError: true });
  renderDetail();
  expect(
    within(
      screen.getByRole("region", { name: "Coworker skill performance" }),
    ).getByRole("table"),
  ).toBeVisible();
  fireEvent.click(
    within(screen.getByRole("alert")).getByRole("button", { name: "Retry" }),
  );
  expect(mockRetry).toHaveBeenCalledTimes(1);
});
it("handles detailed-result failures without fabricated values", () => {
  mockDetails.mockReturnValue({ ...ready, isError: true });
  renderDetail();
  expect(screen.getByRole("alert")).toHaveTextContent(
    "Unable to load question results.",
  );
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
});
it("shows an informational empty-state banner in both tabs", () => {
  mockDetails.mockReturnValue({ ...ready, data: { runs: [] } });
  renderDetail();
  expect(screen.getByRole("status")).toHaveTextContent(
    "No question results are available for this experiment.",
  );
  fireEvent.click(screen.getByRole("tab", { name: "Question results" }));
  expect(screen.getByRole("status")).toHaveTextContent(
    "No question results are available for this experiment.",
  );
});
it("filters and opens real question answers; shows explicit failure signals", async () => {
  renderDetail();
  fireEvent.click(screen.getByRole("tab", { name: "Failure modes" }));
  expect(
    await within(
      screen.getByRole("region", { name: "Failure modes" }),
    ).findByRole("heading", { name: "System error" }),
  ).toBeVisible();
  fireEvent.click(screen.getByRole("tab", { name: "Question results" }));
  fireEvent.change(
    screen.getByRole("searchbox", {
      name: /Search questions, answers, or reasoning/,
    }),
    { target: { value: "Reset" } },
  );
  expect(
    screen.getByRole("heading", { name: /^Question results \(/, level: 2 }),
  ).toBeVisible();
  fireEvent.click(
    await screen.findByRole("button", { name: "Reset password" }),
  );
  // The drawer is named after its title: the question's number and text.
  expect(
    screen.getByRole("dialog", { name: /^Question #\d+ · Reset password/ }),
  ).toHaveTextContent("Use reset");
});
it("enables polling only for a running session", () => {
  mockMetadata.mockReturnValue({ ...ready, data: { status: "running" } });
  renderDetail();
  expect(mockDetails).toHaveBeenCalledWith("session-1", true);
  expect(mockSummary).toHaveBeenCalledWith("session-1", true);
  expect(
    within(
      screen.getByRole("region", { name: "Experiment metrics" }),
    ).getAllByText(/In progress · Provisional/),
  ).toHaveLength(4);
});

it("shows a distinct cancelling callout instead of the ordinary running message", () => {
  mockMetadata.mockReturnValue({ ...ready, data: { status: "cancelling" } });
  renderDetail();
  expect(
    screen.getByRole("progressbar", { name: "Cancelling experiment…" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("progressbar", { name: "Experiment is running" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByText("The run continues after you leave this page."),
  ).not.toBeInTheDocument();
});

it("removes provisional metric labels on completion", () => {
  mockMetadata.mockReturnValue({ ...ready, data: { status: "running" } });
  const view = renderDetail();
  mockMetadata.mockReturnValue({ ...ready, data: { status: "completed" } });
  view.rerender(
    <OdysseyProvider>
      <SessionExperimentDetail
        sessionId="session-1"
        datasetId="dataset-1"
      />
    </OdysseyProvider>,
  );
  expect(
    screen.queryByText(/In progress · Provisional/),
  ).not.toBeInTheDocument();
  expect(mockRetry).toHaveBeenCalledTimes(3);
});

it.each(["completed", "failed", "cancelled"])(
  "uses backend evaluation status and refreshes once on %s",
  (status) => {
    mockMetadata.mockReturnValue({
      ...ready,
      data: { eval_id: "backend-job", status: "running" },
    });
    mockStatus.mockReturnValue({
      ...ready,
      data: { status: "running", experiment_id: "session-1" },
    });
    const view = renderDetail();
    expect(mockStatus).toHaveBeenCalledWith("backend-job", true, "session-1");
    expect(mockDetails).toHaveBeenCalledWith("session-1", false);
    mockStatus.mockReturnValue({
      ...ready,
      data: { status, experiment_id: "session-1" },
    });
    const rerender = () =>
      view.rerender(
        <OdysseyProvider>
          <SessionExperimentDetail
            sessionId="session-1"
            datasetId="dataset-1"
          />
        </OdysseyProvider>,
      );
    rerender();
    expect(
      screen.queryByText(/In progress · Provisional/),
    ).not.toBeInTheDocument();
    expect(mockRetry).toHaveBeenCalledTimes(3);
    rerender();
    expect(mockRetry).toHaveBeenCalledTimes(3);
  },
);

it("ignores another session's stored run and prefers backend identity", () => {
  localStorage.setItem(
    "studio.eval.activeEvalId",
    JSON.stringify([{ datasetId: "dataset-1", evalId: "other-job" }]),
  );
  mockMetadata.mockReturnValue({
    ...ready,
    data: { eval_id: "backend-job", status: "running" },
  });
  renderDetail();
  expect(mockStatus).toHaveBeenLastCalledWith("backend-job", true, "session-1");
});

it("requires a matching session before using the storage fallback", () => {
  localStorage.setItem(
    "studio.eval.activeEvalId",
    JSON.stringify([{ datasetId: "dataset-1", evalId: "stored-job" }]),
  );
  mockMetadata.mockReturnValue({ ...ready });
  mockStatus.mockReturnValue({
    ...ready,
    data: { status: "running", experiment_id: "another-session" },
  });
  const view = renderDetail();
  expect(
    screen.queryByText(/In progress · Provisional/),
  ).not.toBeInTheDocument();
  mockStatus.mockReturnValue({
    ...ready,
    data: { status: "running", experiment_id: "session-1" },
  });
  view.rerender(
    <OdysseyProvider>
      <SessionExperimentDetail
        sessionId="session-1"
        datasetId="dataset-1"
      />
    </OdysseyProvider>,
  );
  expect(screen.getAllByText(/In progress · Provisional/)).toHaveLength(4);
});

it("keeps a run provisional on a status error and provides Retry", () => {
  mockMetadata.mockReturnValue({
    ...ready,
    data: { eval_id: "job", status: "running" },
  });
  mockStatus.mockReturnValue({ ...ready, isError: true });
  renderDetail();
  expect(screen.getAllByText(/In progress · Provisional/)).toHaveLength(4);
  const alert = screen.getByRole("alert");
  expect(alert).toHaveTextContent("Unable to refresh run status");
  fireEvent.click(within(alert).getByRole("button", { name: "Retry" }));
  expect(mockRetry).toHaveBeenCalledTimes(1);
});

it("does not clear a newer locally stored run when the viewed run completes", () => {
  const newer = JSON.stringify([
    { datasetId: "dataset-1", evalId: "newer-job" },
  ]);
  localStorage.setItem("studio.eval.activeEvalId", newer);
  mockMetadata.mockReturnValue({
    ...ready,
    data: { eval_id: "older-job", status: "running" },
  });
  mockStatus.mockReturnValue({
    ...ready,
    data: { status: "completed", experiment_id: "session-1" },
  });
  renderDetail();
  expect(localStorage.getItem("studio.eval.activeEvalId")).toBe(newer);
});
