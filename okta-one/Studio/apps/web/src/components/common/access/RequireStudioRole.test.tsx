import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";

import { useCapabilityContext } from "@/providers/Capability";
import type { CapabilityState, RbacAccessResponse } from "@/lib/capabilities";
import { RequireStudioRole } from "./RequireStudioRole";
import { PLATFORM_TEAM_CONTACT_URL } from "./constants";
import { PAGE_POLICY } from "./pagePolicies";
import type { StudioAccessPage } from "./translations";

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

jest.mock("@okta/odyssey-react-mui", () => ({
  Box: ({ children, sx: _sx, component: Component = "div", ...props }: any) => (
    <Component {...props}>{children}</Component>
  ),
  Button: ({ href, label }: any) => <a href={href}>{label}</a>,
  Callout: ({ linkText, onLinkClick, text, title }: any) => (
    <div role="alert">
      {title} {text}
      <button onClick={onLinkClick}>{linkText}</button>
    </div>
  ),
  Heading1: ({ children }: any) => <h1>{children}</h1>,
  Heading4: ({ children }: any) => <h2>{children}</h2>,
  Link: ({ children, href }: any) => <a href={href}>{children}</a>,
  Paragraph: ({ children }: any) => <p>{children}</p>,
}));

jest.mock("@okta/odyssey-react-mui/icons", () => ({
  LockIcon: () => <svg />,
}));

const mockUseCapabilityContext = useCapabilityContext as jest.MockedFunction<
  typeof useCapabilityContext
>;

const access: RbacAccessResponse = {
  isSuperAdmin: false,
  email: "user@okta.com",
  effectiveRole: "owner",
  ownership: {},
  policies: {},
};

function mockCapabilities(overrides: Partial<CapabilityState>) {
  mockUseCapabilityContext.mockReturnValue({
    access,
    isLoading: false,
    error: null,
    refresh: jest.fn(),
    isSuperAdmin: false,
    owns: () => false,
    hasOwnership: () => false,
    canUsePolicy: () => false,
    hasStudioRole: true,
    ...overrides,
  });
}

function renderGate(page: StudioAccessPage = "tools") {
  return render(
    <RequireStudioRole page={page}>
      <div>page content</div>
    </RequireStudioRole>,
  );
}

describe("RequireStudioRole", () => {
  beforeEach(() => jest.clearAllMocks());

  it("renders the page when the page's policy allows the caller", () => {
    mockCapabilities({ canUsePolicy: () => true });
    renderGate();

    expect(screen.getByText("page content")).toBeInTheDocument();
    expect(screen.queryByTestId("studio-access-required")).toBeNull();
  });

  it("renders the access-required state when the page's policy does not allow the caller", () => {
    mockCapabilities({ canUsePolicy: () => false });
    renderGate();

    expect(screen.getByTestId("studio-access-required")).toBeInTheDocument();
    expect(screen.queryByText("page content")).toBeNull();
    expect(
      screen.queryByText("You don't have access to Okta One Studio yet."),
    ).toBeNull();
    expect(
      screen.getByRole("link", { name: "Contact Platform team" }),
    ).toHaveAttribute("href", PLATFORM_TEAM_CONTACT_URL);
  });

  it.each(Object.entries(PAGE_POLICY))(
    "shows the %s page to a user with no role when %s allows it",
    (page, policy) => {
      // Only this page's own policy passes, so the page cannot be relying on
      // another policy or on having a Studio role.
      const canUsePolicy = jest.fn((key: string) => key === policy);
      mockCapabilities({
        access: { ...access, effectiveRole: "any_user" },
        hasStudioRole: false,
        canUsePolicy,
      });
      renderGate(page as StudioAccessPage);

      expect(screen.getByText("page content")).toBeInTheDocument();
      expect(canUsePolicy).toHaveBeenCalledWith(policy);
    },
  );

  it.each(Object.entries(PAGE_POLICY))(
    "blocks the %s page for a user with a role when %s does not allow it",
    (page) => {
      mockCapabilities({ hasStudioRole: true, canUsePolicy: () => false });
      renderGate(page as StudioAccessPage);

      expect(screen.getByTestId("studio-access-required")).toBeInTheDocument();
      expect(screen.queryByText("page content")).toBeNull();
    },
  );

  it.each<[StudioAccessPage, string, string, string, string]>([
    [
      "dashboard",
      "Dashboard",
      "Build Faster. Govern Smarter. Scale Securely.",
      "Welcome to Okta One Studio.",
      "Contact the Platform team to request access.",
    ],
    [
      "expertAgents",
      "Coworker Skills",
      "Build, generate, and manage coworker skill capabilities",
      "You don't have access to coworker skills.",
      "Contact the Platform team to request access.",
    ],
    [
      "tools",
      "MCP Servers",
      "Manage Model Context Protocol tool servers",
      "You don't have access to tools.",
      "Contact the Platform team to request access.",
    ],
    [
      "data",
      "Unstructured Data",
      "Manage data sources, collections, and RAG indexing pipeline",
      "You don't have access to data sources.",
      "Contact the Platform team to request access.",
    ],
    [
      "coworkers",
      "Coworkers",
      "Meet your digital coworkers and explore their roles and skills.",
      "You don't have access to digital coworkers.",
      "Contact the Platform team to request access.",
    ],
    [
      "play",
      "Chat with coworker skills",
      "Chat with coworker skills in a routing environment or run eval to improve coworker skill quality",
      "Chat is available to owners.",
      "Contact the Platform team to request access.",
    ],
    [
      "datasets",
      "Dataset and experiments",
      "Chat with coworker skills in a routing environment or run eval to improve coworker skill quality",
      "You don't have access to datasets or experiments.",
      "Contact the Platform team to request access.",
    ],
    [
      "observability",
      "Observability",
      "Review conversations and feedback for your coworker skills.",
      "You don't have permission to read feedback.",
      "Contact the Platform team to request access.",
    ],
  ])(
    "shows the %s page's title and no-role message",
    (page, pageTitle, pageDescription, heading, description) => {
      mockCapabilities({
        access: { ...access, effectiveRole: "any_user" },
        hasStudioRole: false,
      });
      renderGate(page);

      expect(
        screen.getByRole("heading", { level: 1, name: pageTitle }),
      ).toBeInTheDocument();
      expect(screen.getByText(pageDescription)).toBeInTheDocument();
      expect(
        screen.getByRole("heading", { level: 2, name: heading }),
      ).toBeInTheDocument();
      expect(screen.getByText(description)).toBeInTheDocument();
    },
  );

  it("holds the page back while access is loading", () => {
    mockCapabilities({ access: null, isLoading: true });
    renderGate();

    expect(screen.getByTestId("studio-access-loading")).toBeInTheDocument();
    expect(
      screen.getByRole("status", { name: "Loading Okta One Studio" }),
    ).toHaveTextContent("Loading...");
    expect(screen.queryByText("Checking your access")).toBeNull();
    expect(screen.queryByText("page content")).toBeNull();
  });

  it("keeps the page mounted while a later refresh is in flight", () => {
    mockCapabilities({ isLoading: true, canUsePolicy: () => true });
    renderGate();

    expect(screen.getByText("page content")).toBeInTheDocument();
  });

  it("holds the page back before the first access request has started", () => {
    mockCapabilities({ access: null, isLoading: false });
    renderGate();

    expect(screen.getByTestId("studio-access-loading")).toBeInTheDocument();
    expect(screen.queryByText("page content")).toBeNull();
  });

  it("shows a retryable error, not access-required, when the check fails", () => {
    const refresh = jest.fn();
    mockCapabilities({
      access: null,
      error: "RBAC access request failed (500)",
      refresh,
    });
    renderGate();

    expect(screen.getByTestId("studio-access-error")).toBeInTheDocument();
    expect(screen.queryByTestId("studio-access-required")).toBeNull();
    expect(screen.queryByText("page content")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(refresh).toHaveBeenCalledTimes(1);
  });
});

describe("RequireStudioRole for the Super Admin console", () => {
  beforeEach(() => jest.clearAllMocks());

  it("shows the console to a Super Admin", () => {
    mockCapabilities({ isSuperAdmin: true, canUsePolicy: () => false });
    renderGate("admin");

    expect(screen.getByText("page content")).toBeInTheDocument();
  });

  it("is not opened by any policy: a caller who can use every policy still needs the role", () => {
    mockCapabilities({ isSuperAdmin: false, canUsePolicy: () => true });
    renderGate("admin");

    expect(screen.queryByText("page content")).toBeNull();
    expect(screen.getByTestId("studio-access-required")).toBeInTheDocument();
  });
});
