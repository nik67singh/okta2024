import { renderHook } from "@testing-library/react";
import {
  getValidatedReturnTo,
  useNavigateWithReturnTo,
  useReturnTo,
  withReturnTo,
  withSearchParams,
} from "./useReturnTo";

const mockPush = jest.fn();
let mockSearchParams = new URLSearchParams();
jest.mock("next/navigation", () => ({
  usePathname: () => "/udp-rag",
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => mockSearchParams,
}));

beforeEach(() => {
  mockPush.mockClear();
  mockSearchParams = new URLSearchParams();
});

describe("useReturnTo", () => {
  it("returns a returnTo within the base path", () => {
    mockSearchParams = new URLSearchParams({
      returnTo: "/udp-rag?tab=collections",
    });
    const { result } = renderHook(() =>
      useReturnTo("/udp-rag", "/udp-rag?tab=data-sources"),
    );
    expect(result.current.returnTo).toBe("/udp-rag?tab=collections");
  });

  it("falls back when returnTo is missing or off-site", () => {
    const { result, rerender } = renderHook(() =>
      useReturnTo("/udp-rag", "/udp-rag?tab=data-sources"),
    );
    expect(result.current.returnTo).toBe("/udp-rag?tab=data-sources");

    mockSearchParams = new URLSearchParams({
      returnTo: "https://evil.example.com/udp-rag",
    });
    rerender();
    expect(result.current.returnTo).toBe("/udp-rag?tab=data-sources");
  });
});

describe("useReturnTo navigateBack", () => {
  it("pushes returnTo with the given params, keeping its other params", () => {
    mockSearchParams = new URLSearchParams({
      returnTo: "/udp-rag?tab=data-sources&ownership=mine",
    });
    const { result } = renderHook(() =>
      useReturnTo("/udp-rag", "/udp-rag?tab=data-sources"),
    );

    result.current.navigateBack({
      tab: "collections",
      "collection-name": "Docs",
    });

    expect(mockPush).toHaveBeenCalledWith(
      "/udp-rag?tab=collections&ownership=mine&collection-name=Docs",
    );
  });

  it("keeps every returnTo param, including repeated filter values", () => {
    mockSearchParams = new URLSearchParams({
      returnTo:
        "/udp-rag?tab=data-sources&dataSourceStatus=draft&dataSourceStatus=active&page=2",
    });
    const { result } = renderHook(() =>
      useReturnTo("/udp-rag", "/udp-rag?tab=data-sources"),
    );

    result.current.navigateBack({
      tab: "data-sources",
      "datasource-name": "HR & Benefits",
      "datasource-id": "ds-1",
    });

    const pushed = new URL(mockPush.mock.calls[0][0], "http://studio");
    expect(pushed.searchParams.getAll("dataSourceStatus")).toEqual([
      "draft",
      "active",
    ]);
    expect(pushed.searchParams.get("page")).toBe("2");
    expect(pushed.searchParams.get("datasource-name")).toBe("HR & Benefits");
    expect(pushed.searchParams.get("datasource-id")).toBe("ds-1");
  });

  it("pushes returnTo unchanged when called without params", () => {
    const { result } = renderHook(() => useReturnTo("/udp-rag", "/udp-rag"));

    result.current.navigateBack();

    expect(mockPush).toHaveBeenCalledWith("/udp-rag");
  });
});

describe("useNavigateWithReturnTo", () => {
  it("pushes the destination with the current URL as returnTo", () => {
    mockSearchParams = new URLSearchParams({ tab: "collections" });
    const { result } = renderHook(() => useNavigateWithReturnTo());

    result.current("/udp-rag/collections/new");

    expect(mockPush).toHaveBeenCalledWith(
      "/udp-rag/collections/new?returnTo=%2Fudp-rag%3Ftab%3Dcollections",
    );
  });
});

describe("withReturnTo", () => {
  it("appends the current pathname and search as returnTo", () => {
    expect(
      withReturnTo("/udp-rag/collections/new", "/udp-rag", "tab=collections"),
    ).toBe("/udp-rag/collections/new?returnTo=%2Fudp-rag%3Ftab%3Dcollections");
  });

  it("omits the search from returnTo when there is none", () => {
    expect(withReturnTo("/udp-rag/collections/new", "/udp-rag", "")).toBe(
      "/udp-rag/collections/new?returnTo=%2Fudp-rag",
    );
  });

  it("uses & when the destination already has a query string", () => {
    expect(
      withReturnTo(
        "/udp-rag/sources/source-1/edit?foo=bar",
        "/udp-rag",
        "tab=data-sources",
      ),
    ).toBe(
      "/udp-rag/sources/source-1/edit?foo=bar&returnTo=%2Fudp-rag%3Ftab%3Ddata-sources",
    );
  });
});

describe("getValidatedReturnTo", () => {
  const basePath = "/udp-rag";
  const fallback = "/udp-rag?tab=collections";

  it("returns the requested value when it matches the base path exactly", () => {
    const searchParams = new URLSearchParams({ returnTo: basePath });
    expect(getValidatedReturnTo(searchParams, basePath, fallback)).toBe(
      basePath,
    );
  });

  it("returns the requested value when it is the base path with a query string", () => {
    const requested = "/udp-rag?tab=collections&ownership=mine";
    const searchParams = new URLSearchParams({ returnTo: requested });
    expect(getValidatedReturnTo(searchParams, basePath, fallback)).toBe(
      requested,
    );
  });

  it("falls back when returnTo is absent", () => {
    const searchParams = new URLSearchParams();
    expect(getValidatedReturnTo(searchParams, basePath, fallback)).toBe(
      fallback,
    );
  });

  it("falls back when returnTo points outside the base path", () => {
    const searchParams = new URLSearchParams({ returnTo: "/other-page" });
    expect(getValidatedReturnTo(searchParams, basePath, fallback)).toBe(
      fallback,
    );
  });

  it("falls back when returnTo is a base-path prefix match without a real boundary", () => {
    const searchParams = new URLSearchParams({ returnTo: "/udp-ragX" });
    expect(getValidatedReturnTo(searchParams, basePath, fallback)).toBe(
      fallback,
    );
  });

  it("falls back when returnTo uses an unsafe scheme", () => {
    const searchParams = new URLSearchParams({
      returnTo: "javascript:alert(1)",
    });
    expect(getValidatedReturnTo(searchParams, basePath, fallback)).toBe(
      fallback,
    );
  });

  it("falls back when returnTo is an off-site absolute URL", () => {
    const searchParams = new URLSearchParams({
      returnTo: "https://evil.example.com/udp-rag",
    });
    expect(getValidatedReturnTo(searchParams, basePath, fallback)).toBe(
      fallback,
    );
  });

  it("falls back when returnTo is protocol-relative", () => {
    const searchParams = new URLSearchParams({
      returnTo: "//evil.example.com/udp-rag",
    });
    expect(getValidatedReturnTo(searchParams, basePath, fallback)).toBe(
      fallback,
    );
  });
});

describe("withSearchParams", () => {
  it("adds params to a URL without a query string", () => {
    expect(withSearchParams("/udp-rag", { tab: "data-sources" })).toBe(
      "/udp-rag?tab=data-sources",
    );
  });

  it("returns the URL unchanged when there are no params", () => {
    expect(withSearchParams("/udp-rag", {})).toBe("/udp-rag");
  });

  it("replaces an existing param and keeps the others", () => {
    expect(
      withSearchParams("/udp-rag?tab=collections&collectionStatus=draft", {
        tab: "data-sources",
        "datasource-id": "source-1",
      }),
    ).toBe(
      "/udp-rag?tab=data-sources&collectionStatus=draft&datasource-id=source-1",
    );
  });
});
