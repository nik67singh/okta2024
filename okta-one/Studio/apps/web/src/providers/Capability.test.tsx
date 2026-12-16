import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { CapabilityProvider, useCapabilityContext } from "./Capability";
import { apiClient } from "@/lib/apiClient";
import { useAuthContext } from "@/providers/Auth";

jest.mock("@/providers/Auth", () => ({
  useAuthContext: jest.fn(),
}));

const mockUseAuthContext = useAuthContext as jest.MockedFunction<
  typeof useAuthContext
>;
const mockFetch = jest.fn();

global.fetch = mockFetch;

function CapabilityProbe() {
  const [refreshResult, setRefreshResult] = React.useState("");
  const {
    access,
    error,
    isLoading,
    isReviewerOnly,
    isSuperAdmin,
    owns,
    hasOwnership,
    canUsePolicy,
    hasStudioRole,
    refresh,
    assumeRole,
    revertRole,
    switchToReviewerView,
    switchToBuilderView,
  } = useCapabilityContext();

  return (
    <div>
      <span data-testid="loading">{String(isLoading)}</span>
      <span data-testid="email">{access?.email ?? "none"}</span>
      <span data-testid="is-super-admin">{String(isSuperAdmin)}</span>
      <span data-testid="is-reviewer-only">{String(isReviewerOnly)}</span>
      <span data-testid="owns-skill">{String(owns("skill", "skill-1"))}</span>
      <span data-testid="has-tools">{String(hasOwnership("tool"))}</span>
      <span data-testid="can-chat">{String(canUsePolicy("chat:use"))}</span>
      <span data-testid="has-studio-role">{String(hasStudioRole)}</span>
      <span data-testid="error">{error ?? "none"}</span>
      <button onClick={() => void refresh()}>Refresh</button>
      <button onClick={() => void assumeRole?.("owner")}>Assume</button>
      <button onClick={() => void revertRole?.()}>Revert</button>
      <button onClick={() => void switchToReviewerView?.()}>
        Reviewer view
      </button>
      <button onClick={() => void switchToBuilderView?.()}>Builder view</button>
      <button
        onClick={() =>
          void refresh({ throwOnError: true }).then(
            () => setRefreshResult("success"),
            () => setRefreshResult("failed"),
          )
        }
      >
        Strict refresh
      </button>
      <span data-testid="refresh-result">{refreshResult}</span>
    </div>
  );
}

function renderProvider() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const result = render(
    <QueryClientProvider client={queryClient}>
      <CapabilityProvider>
        <CapabilityProbe />
      </CapabilityProvider>
    </QueryClientProvider>,
  );
  return { ...result, queryClient };
}

describe("CapabilityProvider", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    window.localStorage.clear();
    mockUseAuthContext.mockReturnValue({
      isAuthenticated: true,
      isLoading: false,
      session: null,
      user: { id: "user-1", email: "uthaiah.bb@okta.com" },
      permissions: [],
      signIn: jest.fn(),
      signOut: jest.fn(),
    } as any);
  });

  it("reports strict refresh failures and supports retry", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      json: async () => ({
        email: "owner@okta.com",
        ownership: {},
        isSuperAdmin: false,
      }),
    });
    renderProvider();
    await waitFor(() =>
      expect(screen.getByTestId("email")).toHaveTextContent("owner@okta.com"),
    );
    mockFetch.mockRejectedValueOnce(new Error("Unavailable"));
    fireEvent.click(screen.getByRole("button", { name: "Strict refresh" }));
    await waitFor(() =>
      expect(screen.getByTestId("refresh-result")).toHaveTextContent("failed"),
    );
    expect(screen.getByTestId("email")).toHaveTextContent("none");
    fireEvent.click(screen.getByRole("button", { name: "Strict refresh" }));
    await waitFor(() =>
      expect(screen.getByTestId("refresh-result")).toHaveTextContent("success"),
    );
    expect(screen.getByTestId("email")).toHaveTextContent("owner@okta.com");
  });

  it("does not fetch while unauthenticated", async () => {
    mockUseAuthContext.mockReturnValue({
      isAuthenticated: false,
      isLoading: false,
      session: null,
      user: null,
      permissions: [],
      signIn: jest.fn(),
      signOut: jest.fn(),
    } as any);

    renderProvider();

    await waitFor(() => expect(mockFetch).not.toHaveBeenCalled());
    expect(screen.getByTestId("email")).toHaveTextContent("none");
  });

  it("does not restore access from an in-flight request after logout", async () => {
    let resolveFetch: ((response: unknown) => void) | undefined;
    mockFetch.mockReturnValue(
      new Promise((resolve) => {
        resolveFetch = resolve;
      }),
    );

    const { queryClient, rerender } = renderProvider();
    await waitFor(() => expect(mockFetch).toHaveBeenCalledTimes(1));
    const signal = mockFetch.mock.calls[0][1].signal as AbortSignal;

    mockUseAuthContext.mockReturnValue({
      isAuthenticated: false,
      isLoading: false,
      session: null,
      user: null,
      permissions: [],
      signIn: jest.fn(),
      signOut: jest.fn(),
    } as any);
    rerender(
      <QueryClientProvider client={queryClient}>
        <CapabilityProvider>
          <CapabilityProbe />
        </CapabilityProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => expect(signal.aborted).toBe(true));
    await act(async () => {
      resolveFetch?.({
        ok: true,
        status: 200,
        json: async () => ({
          isSuperAdmin: true,
          email: "stale-admin@okta.com",
          ownership: {},
        }),
      });
    });

    expect(screen.getByTestId("email")).toHaveTextContent("none");
    expect(screen.getByTestId("is-super-admin")).toHaveTextContent("false");
  });

  it("loads access and exposes typed ownership helpers", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        isSuperAdmin: false,
        email: "uthaiah.bb@okta.com",
        ownership: {
          skill: ["skill-1"],
          tool: ["tool-1"],
        },
      }),
    });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("email")).toHaveTextContent(
        "uthaiah.bb@okta.com",
      ),
    );
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/rbac/access",
      expect.objectContaining({ cache: "no-store" }),
    );
    expect(screen.getByTestId("owns-skill")).toHaveTextContent("true");
    expect(screen.getByTestId("has-tools")).toHaveTextContent("true");
    expect(screen.getByTestId("is-super-admin")).toHaveTextContent("false");
    // No `policies` in this payload (an older backend build, mid-rollout) — canUsePolicy
    // defaults an absent key to false rather than throwing.
    expect(screen.getByTestId("can-chat")).toHaveTextContent("false");
  });

  it("exposes the BTGAI-3248 policy-capability map", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        isSuperAdmin: false,
        email: "uthaiah.bb@okta.com",
        ownership: {},
        policies: {
          "chat:use": { allowed: false, filterByOwner: false },
        },
      }),
    });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("can-chat")).toHaveTextContent("false"),
    );
  });

  it("reports no Studio role for an any_user caller (BTGAI-3773)", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        isSuperAdmin: false,
        email: "uthaiah.bb@okta.com",
        effectiveRole: "any_user",
        ownership: {},
      }),
    });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("email")).toHaveTextContent(
        "uthaiah.bb@okta.com",
      ),
    );
    expect(screen.getByTestId("has-studio-role")).toHaveTextContent("false");
  });

  it("enables the super-admin capability override", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        isSuperAdmin: true,
        email: "admin@okta.com",
        ownership: {},
      }),
    });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("is-super-admin")).toHaveTextContent("true"),
    );
  });

  it("identifies reviewer-only users but keeps reviewer-builders in builder mode", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        canSwitchReviewerView: true,
        isReviewer: true,
        isSuperAdmin: false,
        email: "reviewer@okta.com",
        ownership: {},
      }),
    });

    const { unmount } = renderProvider();
    await waitFor(() =>
      expect(screen.getByTestId("is-reviewer-only")).toHaveTextContent("true"),
    );
    unmount();

    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: async () => ({
        isReviewer: true,
        isSuperAdmin: false,
        email: "builder@okta.com",
        ownership: { skill: ["skill-1"] },
      }),
    });
    renderProvider();
    await waitFor(() =>
      expect(screen.getByTestId("is-reviewer-only")).toHaveTextContent("false"),
    );
  });

  it("uses the server active view for a dual-role reviewer session", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        activeView: "reviewer",
        canSwitchReviewerView: true,
        isReviewer: true,
        isSuperAdmin: false,
        email: "dual-role@okta.com",
        ownership: {},
      }),
    });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("is-reviewer-only")).toHaveTextContent("true"),
    );
  });

  it("persists the selected view locally for an authorized dual-role user", async () => {
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        canSwitchReviewerView: true,
        isReviewer: true,
        isSuperAdmin: false,
        email: "dual-role@okta.com",
        ownership: { skill: ["skill-1"] },
      }),
    });
    renderProvider();
    await waitFor(() =>
      expect(screen.getByTestId("email")).toHaveTextContent(
        "dual-role@okta.com",
      ),
    );

    fireEvent.click(screen.getByRole("button", { name: "Reviewer view" }));
    await waitFor(() =>
      expect(screen.getByTestId("is-reviewer-only")).toHaveTextContent("true"),
    );
    expect(
      window.localStorage.getItem("studio.activeView:dual-role@okta.com"),
    ).toBe("reviewer");
    expect(mockFetch).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Builder view" }));
    await waitFor(() =>
      expect(screen.getByTestId("is-reviewer-only")).toHaveTextContent("false"),
    );
    expect(
      window.localStorage.getItem("studio.activeView:dual-role@okta.com"),
    ).toBe("builder");
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });

  it("restores a persisted reviewer view after refresh", async () => {
    window.localStorage.setItem(
      "studio.activeView:dual-role@okta.com",
      "reviewer",
    );
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        activeView: "builder",
        canSwitchReviewerView: true,
        isReviewer: true,
        isSuperAdmin: true,
        email: "dual-role@okta.com",
        ownership: {},
      }),
    });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("is-reviewer-only")).toHaveTextContent("true"),
    );
  });

  it("keeps server access when local storage is unavailable", async () => {
    jest.spyOn(Storage.prototype, "getItem").mockImplementationOnce(() => {
      throw new DOMException("Storage blocked", "SecurityError");
    });
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        canSwitchReviewerView: true,
        isReviewer: true,
        isSuperAdmin: true,
        email: "dual-role@okta.com",
        ownership: {},
      }),
    });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("email")).toHaveTextContent(
        "dual-role@okta.com",
      ),
    );
    expect(screen.getByTestId("error")).toHaveTextContent("none");
  });

  it("refreshes effective capabilities after assuming and reverting", async () => {
    const assume = jest
      .spyOn(apiClient.rbac, "assumeRole")
      .mockResolvedValue({} as never);
    const revert = jest
      .spyOn(apiClient.rbac, "revertRole")
      .mockResolvedValue(undefined);
    mockFetch.mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        isSuperAdmin: true,
        email: "admin@okta.com",
        ownership: {},
      }),
    });
    const { queryClient } = renderProvider();
    const clear = jest.spyOn(queryClient, "clear");
    await waitFor(() => expect(mockFetch).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: "Assume" }));
    await waitFor(() => expect(assume).toHaveBeenCalledWith({ role: "owner" }));
    await waitFor(() => expect(mockFetch).toHaveBeenCalledTimes(2));

    fireEvent.click(screen.getByRole("button", { name: "Revert" }));
    await waitFor(() => expect(revert).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(mockFetch).toHaveBeenCalledTimes(3));
    expect(clear).toHaveBeenCalledTimes(2);
  });

  it("exposes a request error and clears access", async () => {
    mockFetch.mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ error: "Unauthorized" }),
    });

    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("error")).toHaveTextContent("Unauthorized"),
    );
    expect(screen.getByTestId("email")).toHaveTextContent("none");
  });
});
