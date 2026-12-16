import { act, renderHook } from "@testing-library/react";
import { usePathTabs } from "./usePathTabs";

const mockPush = jest.fn();
let mockPath = "/details/diagnostics";
jest.mock("next/navigation", () => ({
  usePathname: () => mockPath,
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => new URLSearchParams("filter=mine"),
}));
const tabs = [{ id: "diagnostics" }, { id: "questions" }];
beforeEach(() => {
  mockPush.mockClear();
  mockPath = "/details/diagnostics";
});

it("matches nested paths and uses segment boundaries", () => {
  mockPath = "/details/questions/item";
  const { result, rerender } = renderHook(() => usePathTabs(tabs, "/details/"));
  expect(result.current.activeTabId).toBe("questions");
  mockPath = "/details/questions-other";
  rerender();
  expect(result.current.activeTabId).toBe("diagnostics");
});
it("preserves queries and ignores repeated or invalid selection", () => {
  const { result } = renderHook(() => usePathTabs(tabs, "/details/"));
  act(() => {
    result.current.onTabChange("diagnostics");
    result.current.onTabChange("invalid");
  });
  expect(mockPush).not.toHaveBeenCalled();
  act(() => result.current.onTabChange("questions"));
  expect(mockPush).toHaveBeenCalledWith("/details/questions?filter=mine", {
    scroll: false,
  });
});
