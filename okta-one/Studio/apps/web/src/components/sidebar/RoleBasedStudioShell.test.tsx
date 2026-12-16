import React from "react";
import { render, screen } from "@testing-library/react";

import { RoleBasedStudioShell } from "./RoleBasedStudioShell";

const mockReplace = jest.fn();
let mockIsReviewerOnly = false;
let mockIsLoading = false;
let mockAccess: object | null = {};
let mockPathname = "/datasets";

jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
  useRouter: () => ({ replace: mockReplace }),
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    access: mockAccess,
    isLoading: mockIsLoading,
    isReviewerOnly: mockIsReviewerOnly,
  }),
}));

jest.mock("@/features/eval-new/play/ReviewerChatApp", () => ({
  ReviewerChatApp: () => <main>Reviewer chat</main>,
}));

jest.mock(".", () => ({
  SidebarLayout: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="builder-shell">{children}</div>
  ),
}));

beforeEach(() => {
  jest.clearAllMocks();
  mockIsReviewerOnly = false;
  mockIsLoading = false;
  mockAccess = {};
  mockPathname = "/datasets";
});

it("keeps the current shell visible during a background capability refresh", () => {
  mockIsLoading = true;

  render(
    <RoleBasedStudioShell>
      <div>Dashboard</div>
    </RoleBasedStudioShell>,
  );

  expect(screen.getByTestId("builder-shell")).toHaveTextContent("Dashboard");
});

it("does not expose a shell before initial capabilities load", () => {
  mockIsLoading = true;
  mockAccess = null;

  const { container } = render(
    <RoleBasedStudioShell>
      <div>Dashboard</div>
    </RoleBasedStudioShell>,
  );

  expect(container).toBeEmptyDOMElement();
});

it("keeps builders and combined-role users in the standard Studio shell", () => {
  render(
    <RoleBasedStudioShell>
      <div>Dashboard</div>
    </RoleBasedStudioShell>,
  );

  expect(screen.getByTestId("builder-shell")).toHaveTextContent("Dashboard");
  expect(screen.queryByText("Reviewer chat")).not.toBeInTheDocument();
});

it("renders the dedicated chat app and redirects reviewer-only routes", () => {
  mockIsReviewerOnly = true;
  render(
    <RoleBasedStudioShell>
      <div>Dashboard</div>
    </RoleBasedStudioShell>,
  );

  expect(screen.getByText("Reviewer chat")).toBeVisible();
  expect(screen.queryByTestId("builder-shell")).not.toBeInTheDocument();
  expect(mockReplace).toHaveBeenCalledWith("/");
});

it("keeps reviewer thread URLs in the dedicated chat app", () => {
  mockIsReviewerOnly = true;
  mockPathname = "/thread/thread-123";

  render(
    <RoleBasedStudioShell>
      <div>Thread route</div>
    </RoleBasedStudioShell>,
  );

  expect(screen.getByText("Reviewer chat")).toBeVisible();
  expect(mockReplace).not.toHaveBeenCalled();
});

it("redirects builder and Super Admin reviewer URLs into the Play namespace", () => {
  mockPathname = "/thread/thread-123";

  render(
    <RoleBasedStudioShell>
      <div>Thread route</div>
    </RoleBasedStudioShell>,
  );

  expect(mockReplace).toHaveBeenCalledWith("/play/thread/thread-123");
  expect(screen.queryByTestId("builder-shell")).not.toBeInTheDocument();
});
