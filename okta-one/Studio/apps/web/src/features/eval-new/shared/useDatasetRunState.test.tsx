import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useDatasetRunState } from "./useDatasetRunState";
import { persistActiveExperiment } from "./active-experiment-storage";
const mockStatus = jest.fn();
const mockCancel = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      useRunStatus: (...args: unknown[]) => mockStatus(...args),
      cancelRun: (...args: unknown[]) => mockCancel(...args),
    },
  },
}));
beforeEach(() => {
  localStorage.clear();
  mockCancel.mockReset();
  mockStatus.mockReset().mockImplementation((id) => ({
    data: id ? { eval_id: id, status: "running" } : undefined,
  }));
});
function wrapper({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      {children}
    </QueryClientProvider>
  );
}
it("restores only the current dataset and reacts to a confirmed new submission", async () => {
  persistActiveExperiment("other-run", "other");
  const { result } = renderHook(() => useDatasetRunState("dataset"), {
    wrapper,
  });
  expect(result.current.isLocked).toBe(false);
  act(() => persistActiveExperiment("new-run", "dataset"));
  await waitFor(() => expect(result.current.evalId).toBe("new-run"));
  expect(result.current.isLocked).toBe(true);
});
it("does not let stale terminal metadata unlock a newer locally submitted run", async () => {
  persistActiveExperiment("new-run", "dataset");
  mockStatus.mockImplementation((id) => ({
    data: { status: id === "old-run" ? "completed" : "running" },
  }));
  const { result } = renderHook(
    () => useDatasetRunState("dataset", "old-run"),
    { wrapper },
  );
  await waitFor(() => expect(result.current.evalId).toBe("new-run"));
  expect(result.current.isLocked).toBe(true);
});
it("reconciles terminal local tracking with a newer server run", async () => {
  persistActiveExperiment("old-run", "dataset");
  mockStatus.mockImplementation((id) => ({
    data: { status: id === "old-run" ? "completed" : "running" },
  }));
  const { result } = renderHook(
    () => useDatasetRunState("dataset", "new-run"),
    { wrapper },
  );
  await waitFor(() => expect(result.current.evalId).toBe("new-run"));
  expect(result.current.isLocked).toBe(true);
});
it("retains locking on status errors and disables unauthorized cancellation", () => {
  mockStatus.mockReturnValue({ isError: true });
  const { result } = renderHook(() => useDatasetRunState("dataset", "run"), {
    wrapper,
  });
  expect(result.current.isLocked).toBe(true);
  act(() => result.current.cancel());
  expect(mockCancel).not.toHaveBeenCalled();
});
