import { act, renderHook, waitFor } from "@testing-library/react";
import {
  experimentHistoryCsv,
  fetchExperimentHistory,
  useExperimentHistoryDownload,
} from "./useExperimentHistoryDownload";
const mockFetch = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      fetchDatasetExperiments: (...args: unknown[]) => mockFetch(...args),
    },
  },
}));
beforeEach(() => {
  mockFetch.mockReset();
});
it("exports every page and reports progress", async () => {
  mockFetch
    .mockResolvedValueOnce(
      Array.from({ length: 20 }, (_, i) => ({ id: String(i) })),
    )
    .mockResolvedValueOnce([{ id: "last" }]);
  const progress = jest.fn();
  const signal = new AbortController().signal;
  expect(
    await fetchExperimentHistory("dataset", signal, progress),
  ).toHaveLength(21);
  expect(mockFetch).toHaveBeenNthCalledWith(2, "dataset", 20, 20, signal);
  expect(progress.mock.calls).toEqual([[20], [21]]);
});
it("rejects repeated pages and failed later pages", async () => {
  const page = Array.from({ length: 20 }, (_, i) => ({ id: String(i) }));
  mockFetch.mockResolvedValue(page);
  await expect(
    fetchExperimentHistory("dataset", new AbortController().signal),
  ).rejects.toThrow("Repeated");
  mockFetch
    .mockReset()
    .mockResolvedValueOnce(page)
    .mockRejectedValueOnce(new Error("Unavailable"));
  await expect(
    fetchExperimentHistory("dataset", new AbortController().signal),
  ).rejects.toThrow("Unavailable");
});
it("escapes CSV and converts faithfulness and delta exactly once", () => {
  const csv = experimentHistoryCsv([
    {
      id: "one",
      name: "=SUM(1,2)",
      description: 'line "one"\nnext',
      metrics: { hallucination: 0.75 },
      previous_eval_id: "old",
      delta: { hallucination: 0.25 },
    },
  ]);
  expect(csv).toContain(`"'=SUM(1,2)"`);
  expect(csv).toContain('"line ""one""\nnext"');
  expect(csv).toContain('"0.25"');
  expect(csv).toContain('"-0.25"');
});
it("prevents duplicate exports and aborts on unmount", async () => {
  mockFetch.mockImplementation(
    (_id, _offset, _limit, signal: AbortSignal) =>
      new Promise((_resolve, reject) =>
        signal.addEventListener("abort", () =>
          reject(new DOMException("Aborted", "AbortError")),
        ),
      ),
  );
  const { result, unmount } = renderHook(() =>
    useExperimentHistoryDownload("dataset"),
  );
  act(() => {
    void result.current.download();
    void result.current.download();
  });
  expect(mockFetch).toHaveBeenCalledTimes(1);
  const signal = mockFetch.mock.calls[0][3] as AbortSignal;
  unmount();
  expect(signal.aborted).toBe(true);
});
it("does not create a partial download on failure", async () => {
  const create = jest.fn();
  Object.defineProperty(URL, "createObjectURL", {
    configurable: true,
    value: create,
  });
  mockFetch.mockRejectedValue(new Error("Unavailable"));
  const { result } = renderHook(() => useExperimentHistoryDownload("dataset"));
  await act(async () => {
    await result.current.download();
  });
  await waitFor(() => expect(result.current.hasError).toBe(true));
  expect(create).not.toHaveBeenCalled();
});
