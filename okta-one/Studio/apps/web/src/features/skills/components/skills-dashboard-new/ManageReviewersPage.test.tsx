import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { StudioApiError } from "@/lib/apiClient";
import { ManageReviewersPage } from "./ManageReviewersPage";

const push = jest.fn();
const replace = jest.fn();
let pathname = "/coworker-skills/reviewers/mine";

jest.mock("next/navigation", () => ({
  usePathname: () => pathname,
  useRouter: () => ({ push, replace }),
  useSearchParams: () => new URLSearchParams(),
}));

jest.mock("@/providers/Auth", () => ({
  useAuthContext: () => ({ user: { email: "builder@okta.com" } }),
}));

let capabilityAccess: Record<string, unknown> | null;
let capabilityError: string | null;
const refreshCapabilities = jest.fn();

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    access: capabilityAccess,
    error: capabilityError,
    refresh: refreshCapabilities,
  }),
}));

const addReviewer = jest.fn();
const mockUseReviewers = jest.fn(() => ({
  data: reviewers,
  isError: false,
  isLoading: false,
  refetch: refetchReviewers,
}));
const removeReviewer = jest.fn();
const batchRemoveReviewers = jest.fn();
const refetchReviewers = jest.fn();
const refetchUsers = jest.fn();
let reviewers: Array<Record<string, unknown>> = [];
let directoryUsers: Array<Record<string, unknown>> = [];
let directoryError = false;

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    rbac: {
      useReviewers: () => mockUseReviewers(),
      useAddReviewer: () => ({ addReviewer, isPending: false }),
      useRemoveReviewer: () => ({ removeReviewer, isPending: false }),
      useBatchRemoveReviewers: () => ({
        batchRemoveReviewers,
        isPending: false,
      }),
    },
    users: {
      useSearch: () => ({
        data: { users: directoryUsers },
        isError: directoryError,
        isFetching: false,
        refetch: refetchUsers,
      }),
    },
  },
  StudioApiError: jest.requireActual("@/lib/studioApi/studioFetch")
    .StudioApiError,
}));

function reviewer(overrides: Record<string, unknown> = {}) {
  return {
    canRemove: true,
    displayName: "Alex Reviewer",
    email: "alex@okta.com",
    grantedByEmail: "builder@okta.com",
    isSelf: false,
    status: "active",
    userId: "reviewer-1",
    ...overrides,
  };
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <ManageReviewersPage />
    </QueryClientProvider>,
  );
}

describe("ManageReviewersPage", () => {
  beforeEach(() => {
    jest.useFakeTimers();
    reviewers = [];
    directoryUsers = [];
    directoryError = false;
    pathname = "/coworker-skills/reviewers/mine";
    window.history.replaceState(null, "", pathname);
    capabilityAccess = {
      isSuperAdmin: false,
      ownership: { skill: ["skill-1"] },
    };
    capabilityError = null;
    jest.clearAllMocks();
    addReviewer.mockImplementation(async ({ emails }: { emails: string[] }) => {
      const added = emails.map((email, index) => ({
        displayName: directoryUsers.find((user) => user.email === email)
          ?.fullName,
        email,
        granted: true,
        userCreated: true,
        userId: `added-${index}`,
      }));
      reviewers = [
        ...reviewers,
        ...added.map((entry) =>
          reviewer({
            displayName: entry.displayName,
            email: entry.email,
            userId: entry.userId,
          }),
        ),
      ];
      return { reviewers: added };
    });
    removeReviewer.mockImplementation(async (userId: string) => {
      reviewers = reviewers.filter((entry) => entry.userId !== userId);
    });
    batchRemoveReviewers.mockImplementation(
      async ({ userIds }: { userIds: string[] }) => {
        reviewers = reviewers.filter(
          (entry) => !userIds.includes(String(entry.userId)),
        );
        return {
          reviewers: userIds.map((userId) => ({ revoked: true, userId })),
        };
      },
    );
    refetchReviewers.mockImplementation(async () => ({ data: reviewers }));
    refetchUsers.mockResolvedValue({});
  });

  it("does not mount reviewer controls or fetch data before access loads", () => {
    capabilityAccess = null;

    renderPage();

    expect(screen.getByText("Checking reviewer permissions...")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Add" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: /Manage reviewers/ }),
    ).not.toBeInTheDocument();
    expect(mockUseReviewers).not.toHaveBeenCalled();
  });

  it("redirects users without skill ownership without mounting reviewer controls", async () => {
    capabilityAccess = { isSuperAdmin: false, ownership: { skill: [] } };

    renderPage();

    await waitFor(() =>
      expect(replace).toHaveBeenCalledWith("/coworker-skills"),
    );
    expect(
      screen.queryByRole("button", { name: "Add" }),
    ).not.toBeInTheDocument();
    expect(mockUseReviewers).not.toHaveBeenCalled();
  });

  it("allows a Super Admin to manage reviewers without skill ownership", () => {
    capabilityAccess = { isSuperAdmin: true, ownership: { skill: [] } };

    renderPage();

    expect(screen.getByRole("button", { name: "Add" })).toBeVisible();
  });

  afterEach(() => {
    jest.clearAllTimers();
    jest.useRealTimers();
  });

  async function finishSearch() {
    await act(async () => {
      jest.advanceTimersByTime(300);
    });
  }

  it("renders reviewer management as a dedicated detail page", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    renderPage();

    expect(
      screen.getByRole("heading", { name: "Manage reviewers(0)" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Add or remove reviewers for coworker skills"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Back to Coworker skills" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("tab", { name: "Other reviewers" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "My reviewers" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("button", { name: "Remove" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    await user.click(screen.getByRole("button", { name: "Add" }));
    expect(
      screen.getByRole("dialog", { name: "Add reviewer(s)" }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );
  });

  it("adds multiple selected employees immediately", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    directoryUsers = [
      { email: "sam@okta.com", fullName: "Sam Reviewer" },
      { email: "lee@okta.com", fullName: "Lee Reviewer" },
    ];
    renderPage();
    await user.click(screen.getByRole("button", { name: "Add" }));
    const input = screen.getByRole("combobox", { name: /Search by email/ });

    await user.type(input, "sam");
    await finishSearch();
    await user.click(
      await screen.findByRole("option", {
        name: "Sam Reviewer (sam@okta.com)",
      }),
    );
    await user.type(input, "lee");
    await finishSearch();
    await user.click(
      await screen.findByRole("option", {
        name: "Lee Reviewer (lee@okta.com)",
      }),
    );
    await user.click(screen.getByRole("button", { name: "Add" }));

    await waitFor(() =>
      expect(addReviewer).toHaveBeenCalledWith({
        emails: ["sam@okta.com", "lee@okta.com"],
      }),
    );
    expect(await screen.findByText("Sam Reviewer")).toBeInTheDocument();
    expect(screen.getByText("Lee Reviewer")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Sam Reviewer (sam@okta.com) and Lee Reviewer (lee@okta.com) have been added.",
      ),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );
  });

  it("removes one selected reviewer", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    reviewers = [reviewer()];
    renderPage();

    const row = (await screen.findByText("Alex Reviewer")).closest("tr");
    await user.click(within(row!).getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "Remove" }));

    await waitFor(() =>
      expect(removeReviewer).toHaveBeenCalledWith("reviewer-1"),
    );
    await waitFor(() =>
      expect(screen.queryByText("Alex Reviewer")).not.toBeInTheDocument(),
    );
    expect(
      screen.getByText("Alex Reviewer (alex@okta.com) has been removed."),
    ).toBeInTheDocument();
  });

  it("batch removes selected reviewers immediately", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    reviewers = [
      reviewer(),
      reviewer({
        displayName: "Lee Reviewer",
        email: "lee@okta.com",
        userId: "reviewer-2",
      }),
    ];
    renderPage();

    const alexRow = (await screen.findByText("Alex Reviewer")).closest("tr");
    const leeRow = screen.getByText("Lee Reviewer").closest("tr");
    await user.click(within(alexRow!).getByRole("checkbox"));
    await user.click(within(leeRow!).getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "Remove" }));

    await waitFor(() =>
      expect(batchRemoveReviewers).toHaveBeenCalledWith({
        userIds: ["reviewer-1", "reviewer-2"],
      }),
    );
    expect(
      await screen.findByText(
        "Alex Reviewer (alex@okta.com) and Lee Reviewer (lee@okta.com) have been removed.",
      ),
    ).toBeInTheDocument();
  });

  it("uses a dedicated URL for the other-reviewers tab", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    reviewers = [
      reviewer(),
      reviewer({
        canRemove: false,
        displayName: "Protected Reviewer",
        email: "protected@okta.com",
        grantedByEmail: "another.builder@okta.com",
        userId: "reviewer-2",
      }),
    ];
    renderPage();

    expect(screen.queryByText("Protected Reviewer")).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Other reviewers" }));

    expect(window.location.pathname).toBe("/coworker-skills/reviewers/all");
    expect(await screen.findByText("Protected Reviewer")).toBeVisible();
    expect(push).not.toHaveBeenCalled();
  });

  it("shows reviewers from other builders on the all-reviewers URL", async () => {
    pathname = "/coworker-skills/reviewers/all";
    reviewers = [
      reviewer(),
      reviewer({
        canRemove: false,
        displayName: "Protected Reviewer",
        email: "protected@okta.com",
        grantedByEmail: "another.builder@okta.com",
        userId: "reviewer-2",
      }),
    ];

    renderPage();

    const protectedRow = (
      await screen.findByText("Protected Reviewer")
    ).closest("tr");
    expect(within(protectedRow!).getByRole("checkbox")).toBeDisabled();
  });

  it("prevents removal of the signed-in reviewer", async () => {
    reviewers = [reviewer({ canRemove: false, isSelf: true })];
    renderPage();

    const row = (await screen.findByText("Alex Reviewer")).closest("tr");
    expect(within(row!).getByRole("checkbox")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Remove" })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
  });

  it("keeps the add dialog open and shows API errors inside it", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    directoryUsers = [{ email: "sam@okta.com", fullName: "Sam Reviewer" }];
    addReviewer.mockRejectedValueOnce(
      new StudioApiError(
        409,
        "This user is already a reviewer.",
        new Response(null, { status: 409 }),
      ),
    );
    renderPage();

    await user.click(screen.getByRole("button", { name: "Add" }));
    const dialog = screen.getByRole("dialog", { name: "Add reviewer(s)" });
    const input = within(dialog).getByRole("combobox", {
      name: /Search by email/,
    });
    await user.type(input, "sam");
    await finishSearch();
    await user.click(
      await screen.findByRole("option", {
        name: "Sam Reviewer (sam@okta.com)",
      }),
    );
    await user.click(within(dialog).getByRole("button", { name: "Add" }));

    const alert = await within(dialog).findByRole("alert");
    expect(
      within(alert).getByText("This user is already a reviewer."),
    ).toBeVisible();
    expect(dialog).toBeVisible();
  });

  it("keeps a reviewer and shows removal API errors inline", async () => {
    const user = userEvent.setup({ advanceTimers: jest.advanceTimersByTime });
    reviewers = [reviewer()];
    removeReviewer.mockRejectedValueOnce(
      new StudioApiError(
        403,
        "Only the person who added this reviewer can remove them.",
        new Response(null, { status: 403 }),
      ),
    );
    renderPage();

    const row = (await screen.findByText("Alex Reviewer")).closest("tr");
    await user.click(within(row!).getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "Remove" }));

    expect(
      await screen.findByText(
        "Only the person who added this reviewer can remove them.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Alex Reviewer")).toBeInTheDocument();
  });
});
