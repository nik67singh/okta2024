import { act, renderHook } from "@testing-library/react";
import {
  ACTIVE_EXPERIMENT_STORAGE_KEY as key,
  persistActiveExperiment,
  readActiveExperiment,
  useStoredExperiment,
  useClearFinishedExperiment,
} from "./active-experiment-storage";

beforeEach(() => localStorage.clear());
afterEach(() => jest.restoreAllMocks());

it("migrates a legacy run and keeps concurrent dataset runs reactive", () => {
  localStorage.setItem(
    key,
    JSON.stringify({ datasetId: "first", evalId: "old" }),
  );
  const { result } = renderHook(() => useStoredExperiment("second"));
  act(() => persistActiveExperiment("new", "second"));
  expect(result.current?.evalId).toBe("new");
  expect(readActiveExperiment("first")?.evalId).toBe("old");
  renderHook(() => useClearFinishedExperiment("old", "completed"));
  expect(readActiveExperiment("first")).toBeUndefined();
  expect(readActiveExperiment("second")?.evalId).toBe("new");
});

it("persists the confirmed ID", () => {
  persistActiveExperiment("run", "dataset");
  expect(readActiveExperiment()).toEqual({
    datasetId: "dataset",
    evalId: "run",
  });
});

it.each(["completed", "error", "cancelled", "failed", "done"])(
  "clears the matching run when status becomes %s",
  (status) => {
    persistActiveExperiment("run", "dataset");
    const { rerender } = renderHook(
      ({ value }) => useClearFinishedExperiment("run", value),
      { initialProps: { value: "running" } },
    );
    expect(readActiveExperiment()?.evalId).toBe("run");
    rerender({ value: status });
    expect(localStorage.getItem(key)).toBeNull();
  },
);

it.each([undefined, "queued", "running", "cancelling", "unknown"])(
  "retains the ID for nonterminal or unavailable status %s",
  (status) => {
    persistActiveExperiment("run", "dataset");
    renderHook(() => useClearFinishedExperiment("run", status));
    expect(readActiveExperiment()?.evalId).toBe("run");
  },
);

it("does not clear a newer run", () => {
  persistActiveExperiment("new", "dataset");
  renderHook(() => useClearFinishedExperiment("old", "completed"));
  expect(readActiveExperiment()?.evalId).toBe("new");
});

it("tolerates unavailable storage", () => {
  jest.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("Storage blocked");
  });
  jest.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("Storage blocked");
  });
  expect(() => persistActiveExperiment("run", "dataset")).not.toThrow();
  expect(() =>
    renderHook(() => useClearFinishedExperiment("run", "completed")),
  ).not.toThrow();
});

it("restores only the matching dataset", () => {
  persistActiveExperiment("run", "dataset");
  const { result, rerender } = renderHook(({ id }) => useStoredExperiment(id), {
    initialProps: { id: "dataset" },
  });
  expect(result.current?.evalId).toBe("run");
  rerender({ id: "other" });
  expect(result.current).toBeUndefined();
});

it.each(["run", "null", "{}", '{"datasetId":1,"evalId":"run"}'])(
  "ignores invalid storage %s",
  (raw) => {
    localStorage.setItem(key, raw);
    expect(readActiveExperiment()).toBeUndefined();
  },
);
