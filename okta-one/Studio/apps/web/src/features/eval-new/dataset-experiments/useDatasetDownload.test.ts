import { act, renderHook, waitFor } from "@testing-library/react";
import {
  fetchDownloadQuestions,
  useDatasetDownload,
} from "./useDatasetDownload";
const mockQuestions = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: { questions: (...args: unknown[]) => mockQuestions(...args) },
  },
}));
beforeEach(() => mockQuestions.mockReset());
it("fetches all pages before returning the export", async () => {
  mockQuestions
    .mockResolvedValueOnce(
      Array.from({ length: 100 }, (_, i) => ({ id: String(i) })),
    )
    .mockResolvedValueOnce([{ id: "last" }]);
  const signal = new AbortController().signal;
  expect(await fetchDownloadQuestions("dataset", signal)).toHaveLength(101);
  expect(mockQuestions).toHaveBeenLastCalledWith({
    datasetId: "dataset",
    params: { offset: 100, limit: 100 },
    signal,
  });
});
it("fails on an incomplete export and repeated pages", async () => {
  const page = Array.from({ length: 100 }, (_, i) => ({ id: String(i) }));
  mockQuestions
    .mockResolvedValueOnce(page)
    .mockRejectedValueOnce(new Error("offline"));
  await expect(
    fetchDownloadQuestions("dataset", new AbortController().signal),
  ).rejects.toThrow("offline");
  mockQuestions.mockResolvedValue(page);
  await expect(
    fetchDownloadQuestions("dataset", new AbortController().signal),
  ).rejects.toThrow("Repeated");
});
it("does not request data after cancellation", async () => {
  const request = new AbortController();
  request.abort();
  await expect(
    fetchDownloadQuestions("dataset", request.signal),
  ).rejects.toThrow();
  expect(mockQuestions).not.toHaveBeenCalled();
});

it("prevents duplicate downloads, creates a file only on success, and revokes its URL", async () => {
  jest.useFakeTimers();
  URL.createObjectURL = jest.fn(() => "blob:dataset");
  URL.revokeObjectURL = jest.fn();
  const click = jest
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => undefined);
  let resolve!: (value: unknown) => void;
  mockQuestions.mockReturnValue(
    new Promise((done) => {
      resolve = done;
    }),
  );
  const { result } = renderHook(() => useDatasetDownload("dataset"));
  let pending!: Promise<void>;
  act(() => {
    pending = result.current.download();
    void result.current.download();
  });
  expect(mockQuestions).toHaveBeenCalledTimes(1);
  expect(result.current.isDownloading).toBe(true);
  await act(async () => {
    resolve([{ id: "q" }]);
    await pending;
  });
  expect(click).toHaveBeenCalledTimes(1);
  expect(result.current.isDownloading).toBe(false);
  act(() => jest.runOnlyPendingTimers());
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:dataset");
  click.mockRestore();
  jest.useRealTimers();
});

it("retains a retryable error without creating a partial file", async () => {
  URL.createObjectURL = jest.fn();
  mockQuestions.mockRejectedValue(new Error("unavailable"));
  const { result } = renderHook(() => useDatasetDownload("dataset"));
  await act(async () => result.current.download());
  expect(result.current.hasError).toBe(true);
  expect(result.current.isDownloading).toBe(false);
  expect(URL.createObjectURL).not.toHaveBeenCalled();
});

it("aborts outstanding requests on unmount without downloading stale results", async () => {
  URL.createObjectURL = jest.fn();
  let resolve!: (value: unknown) => void;
  mockQuestions.mockReturnValue(
    new Promise((done) => {
      resolve = done;
    }),
  );
  const { result, unmount } = renderHook(() => useDatasetDownload("dataset"));
  act(() => {
    void result.current.download();
  });
  const signal: AbortSignal = mockQuestions.mock.calls[0][0].signal;
  unmount();
  expect(signal.aborted).toBe(true);
  await act(async () => resolve([]));
  await waitFor(() => expect(URL.createObjectURL).not.toHaveBeenCalled());
});
