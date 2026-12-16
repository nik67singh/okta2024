import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  DatasetActiveRun,
  DatasetRunNotice,
  DatasetRunNotices,
} from "./DatasetActiveRun";
const mockStatus = jest.fn();
const mockCancel = jest.fn();
const mockPrefetch = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ prefetch: mockPrefetch }),
}));
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      useRunStatus: (...args: unknown[]) => mockStatus(...args),
      cancelRun: (...args: unknown[]) => mockCancel(...args),
    },
  },
}));
beforeEach(() => {
  mockPrefetch.mockClear();
  mockCancel.mockReset();
  mockStatus.mockReturnValue({
    data: {
      status: "running",
      total: 10,
      completed: 2,
      permissions: { canCancel: true },
    },
  });
});
it("collapses additional notices without unmounting run observers", () => {
  const datasets = ["First", "Second", "Third"].map((name) => ({
    id: name,
    name,
    active_run: { eval_id: name },
  }));
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <DatasetRunNotices datasets={datasets} />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  expect(screen.getByRole("link", { name: "First" })).toHaveAttribute(
    "href",
    "/datasets/First/experiments",
  );
  fireEvent.mouseEnter(screen.getByRole("link", { name: "First" }));
  expect(mockPrefetch).toHaveBeenLastCalledWith("/datasets/First/experiments");
  fireEvent.focus(screen.getByRole("link", { name: "First" }));
  expect(mockPrefetch).toHaveBeenCalledTimes(2);
  expect(screen.getByText("Second")).not.toBeVisible();
  expect(screen.queryByText(/of 10 questions/)).not.toBeInTheDocument();
  expect(screen.queryByText(/continue if you leave/)).not.toBeInTheDocument();
  expect(mockStatus).toHaveBeenCalledWith("Third", true);
  const toggle = screen.getByRole("button", { name: "View more (2)" });
  expect(screen.getAllByRole("status")).toHaveLength(1);
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  fireEvent.click(toggle);
  expect(screen.getByRole("link", { name: "Second" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Third" })).toBeVisible();
  expect(screen.getAllByRole("status")).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "View less" }));
  expect(screen.getByText("Second")).not.toBeVisible();
});
function renderRun() {
  const client = new QueryClient({
    defaultOptions: { mutations: { retry: false }, queries: { retry: false } },
  });
  const invalidate = jest.spyOn(client, "invalidateQueries");
  const view = render(
    <QueryClientProvider client={client}>
      <OdysseyProvider>
        <DatasetActiveRun
          datasetId="dataset"
          evalId="job"
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  return { ...view, invalidate };
}
it("retains the active banner while the first status request loads", () => {
  mockStatus.mockReturnValue({ isLoading: true });
  renderRun();
  expect(screen.getByRole("status")).toHaveTextContent(
    "An experiment is running",
  );
  expect(
    screen.queryByRole("link", { name: "Cancel run" }),
  ).not.toBeInTheDocument();
});

it("keeps the banner visible on transient status failures", () => {
  mockStatus.mockReturnValue({ isError: true, refetch: jest.fn() });
  renderRun();
  expect(screen.getByRole("status")).toHaveTextContent(
    "An experiment is running",
  );
  expect(screen.getByRole("alert")).toBeVisible();
  expect(screen.getByRole("button", { name: "Retry" })).toBeVisible();
});
it.each([undefined, { canCancel: false }])(
  "does not expose cancellation without explicit permission %j",
  (permissions) => {
    mockStatus.mockReturnValue({
      data: { status: "running", total: 10, completed: 2, permissions },
    });
    renderRun();
    expect(
      screen.queryByRole("link", { name: "Cancel run" }),
    ).not.toBeInTheDocument();
  },
);
it("locks cancellation during the request and refreshes only the matching dataset/job on success", async () => {
  let resolve!: (value: unknown) => void;
  mockCancel.mockReturnValue(
    new Promise((done) => {
      resolve = done;
    }),
  );
  const { invalidate } = renderRun();
  fireEvent.click(screen.getByRole("link", { name: "Cancel run" }));
  await waitFor(() => expect(screen.getByText("Cancelling...")).toBeVisible());
  expect(
    screen.queryByRole("link", { name: "Cancel run" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByText("Cancelling..."));
  expect(mockCancel).toHaveBeenCalledTimes(1);
  resolve({ status: "completed" });
  await waitFor(() =>
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: ["studio", "eval", "status", "job"],
    }),
  );
  expect(invalidate).toHaveBeenCalledWith({
    queryKey: ["studio", "eval", "experiments", "dataset"],
  });
  expect(screen.queryByText(/successfully cancelled/i)).not.toBeInTheDocument();
});
it("allows retry after cancellation fails and does not claim completion", async () => {
  mockCancel.mockRejectedValue(new Error("unavailable"));
  renderRun();
  fireEvent.click(screen.getByRole("link", { name: "Cancel run" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unable to cancel the run.",
  );
  expect(screen.getByRole("link", { name: "Cancel run" })).toBeVisible();
});
it("removes the lock banner when the matching run is terminal despite stale metadata", () => {
  mockStatus.mockReturnValue({
    data: {
      status: "cancelled",
      total: 10,
      completed: 2,
      permissions: { canCancel: true },
    },
  });
  renderRun();
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("link", { name: "Cancel run" }),
  ).not.toBeInTheDocument();
});

it.each(["cancelled", "completed"])(
  "announces an observed run becoming %s with purpose-based dismissal",
  async (status) => {
    const client = new QueryClient();
    const renderNotice = () => (
      <QueryClientProvider client={client}>
        <OdysseyProvider>
          <DatasetRunNotice
            dataset={{
              id: "dataset",
              name: "Support",
              active_run: { eval_id: "job" },
            }}
          />
        </OdysseyProvider>
      </QueryClientProvider>
    );
    const view = render(renderNotice());
    expect(screen.getByRole("link", { name: "Support" })).toBeVisible();
    mockStatus.mockReturnValue({ data: { status } });
    view.rerender(renderNotice());
    const message =
      status === "cancelled"
        ? "Run canceled for Support. You can start another run."
        : "Run completed for Support. Results are ready.";
    expect(await screen.findByText(message)).toBeVisible();
    expect(
      screen.queryByText(/An experiment is running/),
    ).not.toBeInTheDocument();
    if (status === "cancelled") {
      fireEvent.click(screen.getByRole("button", { name: /close|dismiss/i }));
      await waitFor(() =>
        expect(screen.queryByText(message)).not.toBeInTheDocument(),
      );
    } else {
      expect(
        screen.queryByRole("button", { name: /close|dismiss/i }),
      ).not.toBeInTheDocument();
    }
  },
);

it("does not announce historical completed runs on initial load", () => {
  mockStatus.mockReturnValue({ data: { status: "completed" } });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <DatasetRunNotice
          dataset={{
            id: "dataset",
            name: "Support",
            active_run: { eval_id: "job" },
          }}
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  expect(screen.queryByText(/Results are ready/)).not.toBeInTheDocument();
});
