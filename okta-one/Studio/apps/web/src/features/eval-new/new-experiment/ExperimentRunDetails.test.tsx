import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ExperimentRunDetails } from "./ExperimentRunDetails";

const mockUseRunStatus = jest.fn();
const mockCancelRun = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      useRunStatus: (...args: unknown[]) => mockUseRunStatus(...args),
      cancelRun: (...args: unknown[]) => mockCancelRun(...args),
    },
  },
}));
jest.mock("next/navigation", () => ({
  usePathname: () => "",
  useRouter: () => ({ push: jest.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

const client = new QueryClient({
  defaultOptions: { mutations: { retry: false } },
});

it("shows the active banner and progress, then completion or failure", () => {
  mockUseRunStatus.mockReturnValue({
    data: { status: "running", completed: 2, total: 5 },
    isError: false,
  });
  const { rerender } = render(
    <QueryClientProvider client={client}>
      <OdysseyProvider>
        <ExperimentRunDetails
          evalId="eval-1"
          datasetId="dataset-1"
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  expect(mockUseRunStatus).toHaveBeenCalledWith("eval-1");
  expect(screen.getByText("2 of 5 questions completed")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent(
    "Other runs are unavailable until it finishes",
  );
  expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Cancel run" }),
  ).not.toBeInTheDocument();
  mockUseRunStatus.mockReturnValue({
    data: { status: "completed", completed: 5, total: 5 },
    isError: false,
  });
  rerender(
    <QueryClientProvider client={client}>
      <OdysseyProvider>
        <ExperimentRunDetails
          evalId="eval-1"
          datasetId="dataset-1"
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  expect(screen.getByText("Experiment completed.")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent("Experiment completed.");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(
    screen.queryByLabelText(
      "Experiment in progress. Results will update automatically.",
    ),
  ).not.toBeInTheDocument();
  mockUseRunStatus.mockReturnValue({
    data: { status: "failed", completed: 2, total: 5 },
    isError: false,
  });
  rerender(
    <QueryClientProvider client={client}>
      <OdysseyProvider>
        <ExperimentRunDetails
          evalId="eval-1"
          datasetId="dataset-1"
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  expect(screen.getByRole("alert")).toHaveTextContent("Experiment failed.");
});

it("allows cancelling a running experiment when permitted", async () => {
  mockCancelRun.mockResolvedValue({ status: "cancelled" });
  mockUseRunStatus.mockReturnValue({
    data: {
      status: "running",
      completed: 0,
      total: 5,
      permissions: { canCancel: true },
    },
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <ExperimentRunDetails
          evalId="eval-2"
          datasetId="dataset-1"
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Cancel run" }));
  await waitFor(() => expect(mockCancelRun).toHaveBeenCalledWith("eval-2"));
});
