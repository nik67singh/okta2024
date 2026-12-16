import { act, renderHook } from "@testing-library/react";
import { useUtterancePagination } from "./use-utterance-pagination";

describe("useUtterancePagination", () => {
  it("uses one-based Odyssey pages and resets when the page size changes", () => {
    const { result } = renderHook(() => useUtterancePagination(35, 10));
    expect(result.current.pageIndex).toBe(1);
    act(() =>
      result.current.onPaginationChange({ pageIndex: 3, pageSize: 10 }),
    );
    expect(result.current.pageIndex).toBe(3);
    act(() =>
      result.current.onPaginationChange({ pageIndex: 3, pageSize: 20 }),
    );
    expect(result.current.pageIndex).toBe(1);
    expect(result.current.pageSize).toBe(20);
  });

  it("clamps the page when deletion removes the last page", () => {
    const { result, rerender } = renderHook(
      ({ total }) => useUtterancePagination(total, 10),
      {
        initialProps: { total: 21 },
      },
    );
    act(() =>
      result.current.onPaginationChange({ pageIndex: 3, pageSize: 10 }),
    );
    rerender({ total: 20 });
    expect(result.current.pageIndex).toBe(2);
    rerender({ total: 21 });
    expect(result.current.pageIndex).toBe(2);
    rerender({ total: 0 });
    expect(result.current.pageIndex).toBe(1);
  });

  it("resets after filtering and rejects invalid page input", () => {
    const { result } = renderHook(() => useUtterancePagination(35, 10));
    act(() =>
      result.current.onPaginationChange({ pageIndex: 2, pageSize: 10 }),
    );
    act(() => result.current.resetPage());
    expect(result.current.pageIndex).toBe(1);
    act(() =>
      result.current.onPaginationChange({ pageIndex: -1, pageSize: 0 }),
    );
    expect(result.current.pageIndex).toBe(1);
    expect(result.current.pageSize).toBe(1);
  });
});
