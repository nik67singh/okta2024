import { act, renderHook } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { StudioApiError } from "@/lib/apiClient";
import { ACTIVE_EXPERIMENT_STORAGE_KEY } from "../shared/active-experiment-storage";
import {
  STARTED_EXPERIMENT_KEY,
  useStartExperiment,
} from "./useStartExperiment";

const mockRun = jest.fn();
const mockPush = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ push: mockPush }) }));
jest.mock("@/lib/apiClient", () => ({
  StudioApiError: jest.requireActual("@/lib/apiClient").StudioApiError,
  apiClient: { eval: { runRouting: (...args: unknown[]) => mockRun(...args) } },
}));
beforeEach(() => {
  jest.clearAllMocks();
  localStorage.clear();
});
function setup() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const hook = renderHook(useStartExperiment, {
    wrapper: ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={cache}>{children}</QueryClientProvider>
    ),
  });
  return { ...hook, cache };
}
const dataset = { id: "dataset", name: "Support" };
const selection = { agents: [], allActive: true };

it("submits all-active without manual agents, guards duplicates and caches success", async () => {
  let finish!: (value: { eval_id: string }) => void;
  mockRun.mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const { result, cache } = setup();
  let pending!: Promise<void>;
  act(() => {
    pending = result.current.start(dataset, "routing_quality", selection);
    void result.current.start(dataset, "routing_quality", selection);
  });
  expect(mockRun).toHaveBeenCalledTimes(1);
  expect(mockRun).toHaveBeenCalledWith({
    dataset_id: "dataset",
    eval_type: "routing_quality",
    all_active: true,
    skill_ids: [],
  });
  await act(async () => {
    finish({ eval_id: "run" });
    await pending;
  });
  expect(cache.getQueryData(STARTED_EXPERIMENT_KEY)).toEqual({
    dataset,
    evalId: "run",
  });
  expect(mockPush).toHaveBeenCalledWith("/datasets/dataset/experiments");
  expect(
    JSON.parse(localStorage.getItem(ACTIVE_EXPERIMENT_STORAGE_KEY)!),
  ).toEqual([{ datasetId: "dataset", evalId: "run" }]);
});

it("sends the chosen agents with all-active so the dataset's own agent stays in the run", async () => {
  mockRun.mockResolvedValueOnce({ eval_id: "run" });
  const { result } = setup();
  await act(async () => {
    await result.current.start(dataset, "routing_quality", {
      agents: [{ skill_id: "draft", skill_name: "PM Northstar" }],
      allActive: true,
    });
  });
  expect(mockRun).toHaveBeenCalledWith({
    dataset_id: "dataset",
    eval_type: "routing_quality",
    all_active: true,
    skill_ids: ["draft"],
  });
});

it("refreshes the dataset's experiments list so the new run is there when the page opens", async () => {
  mockRun.mockResolvedValueOnce({ eval_id: "run" });
  const { result, cache } = setup();
  const invalidate = jest.spyOn(cache, "invalidateQueries");
  await act(async () => {
    await result.current.start(dataset, "routing_quality", selection);
  });
  expect(invalidate).toHaveBeenCalledWith({
    queryKey: ["studio", "eval", "experiments", "dataset"],
  });
  expect(invalidate).toHaveBeenCalledWith({
    queryKey: ["studio", "eval", "datasets"],
  });
});

it("submits the explicit agent list when not in all-active mode", async () => {
  mockRun.mockResolvedValueOnce({ eval_id: "run" });
  const { result } = setup();
  await act(async () => {
    await result.current.start(dataset, "routing_quality", {
      agents: [
        { skill_id: "a", skill_name: "Alpha" },
        { skill_id: "b", skill_name: "Bravo" },
      ],
      allActive: false,
    });
  });
  expect(mockRun).toHaveBeenCalledWith({
    dataset_id: "dataset",
    eval_type: "routing_quality",
    all_active: false,
    skill_ids: ["a", "b"],
  });
});

it.each([
  [403, "forbidden"],
  [409, "locked"],
  [428, "connection"],
  [500, "failed"],
])("maps HTTP %s and permits retry", async (status, error) => {
  mockRun.mockRejectedValueOnce(
    new StudioApiError(
      Number(status),
      "Failed",
      new Response(null, { status: Number(status) }),
    ),
  );
  const { result } = setup();
  await act(async () => {
    await result.current.start(dataset, "routing_quality", selection);
  });
  expect(result.current.error).toBe(error);
  expect(result.current.isStarting).toBe(false);
  expect(mockPush).not.toHaveBeenCalled();
  expect(localStorage.getItem(ACTIVE_EXPERIMENT_STORAGE_KEY)).toBeNull();
  mockRun.mockResolvedValueOnce({ eval_id: "retry" });
  await act(async () => {
    await result.current.start(dataset, "routing_quality", selection);
  });
  expect(mockRun).toHaveBeenCalledTimes(2);
  expect(mockPush).toHaveBeenCalledTimes(1);
  expect(result.current.error).toBeUndefined();
});

it("does not redirect after leaving while a run starts", async () => {
  let finish!: (value: { eval_id: string }) => void;
  mockRun.mockReturnValue(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const { result, unmount, cache } = setup();
  let pending!: Promise<void>;
  act(() => {
    pending = result.current.start(dataset, "routing_quality", selection);
  });
  unmount();
  await act(async () => {
    finish({ eval_id: "run" });
    await pending;
  });
  expect(mockPush).not.toHaveBeenCalled();
  expect(cache.getQueryData(STARTED_EXPERIMENT_KEY)).toEqual({
    dataset,
    evalId: "run",
  });
});
