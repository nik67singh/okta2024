import { fetchAllExperimentDetails } from "./experiment-details";
import { evalExperimentDetailedResultsApiEvalExperimentsSessionIdDetailedResultsGet as getDetails } from "@/lib/generated/studio/eval/eval";

jest.mock("@/lib/generated/studio/eval/eval", () => ({
  evalExperimentDetailedResultsApiEvalExperimentsSessionIdDetailedResultsGet:
    jest.fn(),
}));
const request = jest.mocked(getDetails);
const response = (
  runs: { question: string; run_id?: string }[],
  total = 3,
) => ({
  data: { session_id: "s", total_runs: total, runs },
  status: 200 as const,
  headers: new Headers(),
});
beforeEach(() => request.mockReset());
it("loads successive offsets until all results are available", async () => {
  request
    .mockResolvedValueOnce(response([{ question: "a" }, { question: "b" }]))
    .mockResolvedValueOnce(response([{ question: "c" }]));
  const signal = new AbortController().signal;
  expect((await fetchAllExperimentDetails("s", signal)).runs).toHaveLength(3);
  expect(request).toHaveBeenNthCalledWith(
    2,
    "s",
    { limit: 500, offset: 2 },
    { signal },
  );
});
it("handles an empty complete run", async () => {
  request.mockResolvedValueOnce(response([], 0));
  expect((await fetchAllExperimentDetails("s")).runs).toEqual([]);
  expect(request).toHaveBeenCalledTimes(1);
});
it("does not return partial results when another page fails", async () => {
  request
    .mockResolvedValueOnce(response([{ question: "a" }]))
    .mockRejectedValueOnce(new Error("unavailable"));
  await expect(fetchAllExperimentDetails("s")).rejects.toThrow("unavailable");
});
it("rejects an empty premature page and repeated run IDs", async () => {
  request
    .mockResolvedValueOnce(response([{ question: "a", run_id: "a" }]))
    .mockResolvedValueOnce(response([]));
  await expect(fetchAllExperimentDetails("s")).rejects.toThrow("Incomplete");
  request
    .mockResolvedValueOnce(response([{ question: "a", run_id: "a" }]))
    .mockResolvedValueOnce(response([{ question: "a", run_id: "a" }]));
  await expect(fetchAllExperimentDetails("s")).rejects.toThrow("Repeated");
});
it("stops fetching when cancelled", async () => {
  const controller = new AbortController();
  request.mockImplementationOnce(async () => {
    controller.abort();
    return response([{ question: "a" }]);
  });
  await expect(
    fetchAllExperimentDetails("s", controller.signal),
  ).rejects.toThrow();
  expect(request).toHaveBeenCalledTimes(1);
});
