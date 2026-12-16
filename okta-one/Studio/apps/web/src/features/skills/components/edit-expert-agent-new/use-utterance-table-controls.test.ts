import { act, renderHook } from "@testing-library/react";
import { normalizeCollisionMatches } from "./collision-matches";
import { useUtteranceTableControls } from "./use-utterance-table-controls";

const rows = Array.from({ length: 12 }, (_, index) => ({
  utterance: `Question ${index + 1}`,
}));
const matches = normalizeCollisionMatches(
  [
    {
      utterance_text: "Question 12",
      matched_skill_id: "other",
      matched_skill_name: "Other",
      matched_utterance_text: "Other question",
      similarity: 0.9,
    },
    {
      utterance_text: "Question 2",
      matched_skill_id: "other",
      matched_skill_name: "Other",
      matched_utterance_text: "Second question",
      similarity: 0.5,
    },
  ],
  rows.map((row) => row.utterance),
);

describe("useUtteranceTableControls", () => {
  it("does not include unchecked utterances in the no-collision filter", () => {
    const { result } = renderHook(() =>
      useUtteranceTableControls(rows, { "question 1": [] }),
    );
    act(() =>
      result.current.handleFiltersChange([
        { id: "severity", label: "Severity", variant: "select", value: "none" },
      ]),
    );
    expect(result.current.filteredRows).toEqual([rows[0]]);
  });
  it("starts with no active filter and restores all rows when filters are cleared", () => {
    const { result } = renderHook(() =>
      useUtteranceTableControls(rows, matches),
    );
    expect(result.current.filters[0].value).toBeUndefined();
    expect(result.current.filters[0].label).toBe("Collision severity");
    expect(
      result.current.filters[0].options?.map((option) => option.value),
    ).toEqual(["high", "medium", "low", "none"]);
    expect(result.current.filteredRows).toEqual(rows);
    act(() =>
      result.current.handleFiltersChange([
        { id: "severity", label: "Severity", variant: "select", value: "high" },
      ]),
    );
    expect(result.current.filteredRows).toEqual([rows[11]]);
    act(() => result.current.handleFiltersChange([]));
    expect(result.current.filters[0].value).toBeUndefined();
    expect(result.current.filteredRows).toEqual(rows);
    expect(result.current.pageIndex).toBe(1);
  });

  it("exposes no severity filter and never hides rows by severity when disabled", () => {
    const { result } = renderHook(() =>
      useUtteranceTableControls(rows, matches, false),
    );
    expect(result.current.filters).toEqual([]);
    act(() =>
      result.current.handleFiltersChange([
        { id: "severity", label: "Severity", variant: "select", value: "none" },
      ]),
    );
    expect(result.current.filteredRows).toEqual(rows);
  });

  it("searches across pages and combines search and severity filters without changing source rows", () => {
    const { result } = renderHook(() =>
      useUtteranceTableControls(rows, matches),
    );
    act(() => result.current.onPaginationChange({ pageIndex: 2, pageSize: 5 }));
    expect(result.current.visibleRows).toEqual(rows.slice(5, 10));
    act(() => result.current.handleSearchChange(" QUESTION 1 "));
    expect(result.current.pageIndex).toBe(1);
    expect(result.current.filteredRows).toEqual([rows[0], ...rows.slice(9)]);
    act(() =>
      result.current.handleFiltersChange([
        { id: "severity", label: "Severity", variant: "select", value: "high" },
      ]),
    );
    expect(result.current.visibleRows).toEqual([rows[11]]);
    act(() => result.current.handleSearchChange("unmatched"));
    expect(result.current.filteredRows).toEqual([]);
    expect(result.current.maxPageIndex).toBe(1);
    expect(rows).toHaveLength(12);
    expect(matches["question 12"]).toHaveLength(1);
  });

  it.each([
    ["high", 1],
    ["medium", 1],
    ["low", 0],
    ["none", 10],
    ["all", 12],
    [undefined, 12],
    ["invalid", 12],
  ])(
    "filters %s and resets the page only when the filter changes",
    (value, count) => {
      const { result } = renderHook(() =>
        useUtteranceTableControls(rows, matches),
      );
      act(() =>
        result.current.onPaginationChange({ pageIndex: 2, pageSize: 5 }),
      );
      act(() =>
        result.current.handleFiltersChange([
          { id: "severity", label: "Severity", variant: "select", value },
        ]),
      );
      expect(result.current.pageIndex).toBe(count === 12 ? 2 : 1);
      expect(result.current.filteredRows).toHaveLength(count as number);
    },
  );

  it("ignores delayed initial search and filter callbacks after changing pages", () => {
    const { result } = renderHook(() =>
      useUtteranceTableControls(rows, matches),
    );
    act(() => result.current.onPaginationChange({ pageIndex: 2, pageSize: 5 }));
    act(() => result.current.handleSearchChange(""));
    act(() => result.current.handleFiltersChange(result.current.filters));
    expect(result.current.pageIndex).toBe(2);
    expect(result.current.visibleRows).toEqual(rows.slice(5, 10));
  });

  it("resets for page size changes and clamps pages when rows change", () => {
    const { result, rerender } = renderHook(
      ({ data }) => useUtteranceTableControls(data, matches),
      { initialProps: { data: rows } },
    );
    act(() => result.current.onPaginationChange({ pageIndex: 3, pageSize: 5 }));
    act(() =>
      result.current.onPaginationChange({ pageIndex: 3, pageSize: 10 }),
    );
    expect(result.current.pageIndex).toBe(1);
    expect(result.current.visibleRows).toHaveLength(10);
    act(() =>
      result.current.onPaginationChange({ pageIndex: 2, pageSize: 10 }),
    );
    rerender({ data: rows.slice(0, 3) });
    expect(result.current.pageIndex).toBe(1);
    expect(result.current.visibleRows).toHaveLength(3);
  });
});
