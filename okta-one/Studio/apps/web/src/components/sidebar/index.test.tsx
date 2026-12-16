import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { UDP_RAG_ADMIN_GROUP } from "@/lib/rag-groups";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { SidebarLayout } from ".";
import { createVisibleSideNavItems } from "./nav-utils";

let mockPathname = "/";
let mockIsNarrowScreen = false;
const mockRouterPush = jest.fn();
const mockRouterRefresh = jest.fn();
const mockRouterPrefetch = jest.fn();
const mockReloadPage = jest.fn();

jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
  useRouter: () => ({
    push: mockRouterPush,
    refresh: mockRouterRefresh,
    prefetch: mockRouterPrefetch,
  }),
}));

jest.mock("@mui/material/useMediaQuery", () => () => mockIsNarrowScreen);

jest.mock("@/providers/Auth", () => ({
  useAuthContext: jest.fn(),
}));

jest.mock("@/lib/browser", () => ({
  reloadPage: () => mockReloadPage(),
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

jest.mock("sonner", () => ({
  toast: { error: jest.fn(), success: jest.fn() },
}));

let mockIsPendoActive = true;

jest.mock("@/lib/pendo", () => ({
  usePendoActive: () => mockIsPendoActive,
}));

jest.mock("@/providers/MCP", () => ({
  MCPProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

jest.mock("lucide-react", () => ({
  Database: () => <svg aria-hidden="true" />,
  FlaskConical: () => <svg aria-hidden="true" />,
  Folder: () => <svg aria-hidden="true" />,
  LayoutDashboard: () => <svg aria-hidden="true" />,
  Search: () => <svg aria-hidden="true" />,
  Sparkles: () => <svg aria-hidden="true" />,
  Users: () => <svg aria-hidden="true" />,
  Wrench: () => <svg aria-hidden="true" />,
}));

jest.mock("@okta/odyssey-react-mui", () => ({
  odysseyTranslate: (key: string, values?: Record<string, string>) => {
    const enTranslations = jest.requireActual("@/locales/en.json") as Record<
      string,
      string
    >;
    const text = enTranslations[key] ?? key;

    return Object.entries(values ?? {}).reduce(
      (translatedText, [valueKey, value]) =>
        translatedText.replace(`{{${valueKey}}}`, value),
      text,
    );
  },
  Box: ({
    children,
    component: Component = "div",
    id,
    sx,
    testId,
  }: {
    children?: React.ReactNode;
    component?: React.ElementType;
    id?: string;
    sx?: Record<string, unknown>;
    testId?: string;
  }) => (
    <Component
      data-se={testId}
      data-sx={JSON.stringify(sx ?? {})}
      id={id}
    >
      {children}
    </Component>
  ),
  Radio: ({
    isChecked,
    label,
    name,
    onChange,
    value,
  }: {
    isChecked?: boolean;
    label: string;
    name?: string;
    onChange?: (event: unknown, checked: boolean) => void;
    value: string;
  }) => (
    <label>
      <input
        checked={isChecked ?? false}
        name={name}
        onChange={(event) => onChange?.(event, true)}
        type="radio"
        value={value}
      />
      {label}
    </label>
  ),
  RadioGroup: ({
    children,
    label,
  }: {
    children: React.ReactNode;
    label: string;
  }) => <fieldset aria-label={label}>{children}</fieldset>,
  Button: ({
    isDisabled,
    label,
    onClick,
  }: {
    isDisabled?: boolean;
    label: string;
    onClick?: () => void;
  }) => (
    <button
      disabled={isDisabled}
      onClick={onClick}
      type="button"
    >
      {label}
    </button>
  ),
  Dialog: ({
    children,
    isOpen,
    primaryCallToActionComponent,
    secondaryCallToActionComponent,
    title,
  }: {
    children: React.ReactNode;
    isOpen: boolean;
    primaryCallToActionComponent: React.ReactNode;
    secondaryCallToActionComponent: React.ReactNode;
    title: string;
  }) =>
    isOpen ? (
      <div
        role="dialog"
        aria-label={title}
      >
        {children}
        {primaryCallToActionComponent}
        {secondaryCallToActionComponent}
      </div>
    ) : null,
  Heading3: ({ children }: { children: React.ReactNode }) => (
    <h3>{children}</h3>
  ),
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
  MenuItem: ({
    children,
    isDisabled,
    onClick,
  }: {
    children: React.ReactNode;
    isDisabled?: boolean;
    onClick?: () => void;
  }) => (
    <button
      disabled={isDisabled}
      onClick={onClick}
      type="button"
    >
      {children}
    </button>
  ),
  Subordinate: ({ children }: { children: React.ReactNode }) => (
    <span>{children}</span>
  ),
}));

jest.mock("@okta/odyssey-react-mui/icons", () => ({
  ExpandLeftIcon: () => <svg aria-hidden="true" />,
}));

jest.mock("@okta/odyssey-react-mui/labs", () => ({
  UserProfileMenuButton: ({
    orgName,
    popoverContent,
    profileIcon,
    userName,
  }: {
    orgName: string;
    popoverContent: React.ReactNode;
    profileIcon?: React.ReactNode;
    userName: string;
  }) => (
    <div>
      <button type="button">
        {profileIcon}
        {userName}
        {orgName}
      </button>
      {popoverContent}
    </div>
  ),
}));

jest.mock("@okta/odyssey-react-mui/ui-shell", () => ({
  SideNav: ({
    footerComponent,
    logoProps,
    sideNavItems,
    testId,
    isCollapsible,
    hasSessionStorageState,
  }: {
    footerComponent: React.ReactNode;
    logoProps?: {
      logoComponent?: React.ReactNode;
      href?: string;
      ariaLabel?: string;
      onClick?: (event: React.MouseEvent<HTMLAnchorElement>) => void;
    };
    sideNavItems: Array<{
      href?: string;
      id: string;
      isDisabled?: boolean;
      isSectionHeader?: boolean;
      isSelected?: boolean;
      label: string;
      onClick?: (event: React.SyntheticEvent) => void;
      nestedNavItems?: Array<{
        id: string;
        label: string;
        href?: string;
        isSelected?: boolean;
        onClick?: (event: React.SyntheticEvent) => void;
      }>;
    }>;
    testId?: string;
    isCollapsible?: boolean;
    hasSessionStorageState?: boolean;
  }) => (
    <nav
      aria-label="Studio navigation"
      data-se={testId}
      data-collapsible={isCollapsible}
      data-persistent={hasSessionStorageState}
    >
      <a
        href={logoProps?.href}
        aria-label={logoProps?.ariaLabel}
        onClick={logoProps?.onClick}
      >
        {logoProps?.logoComponent}
      </a>
      <ul>
        {sideNavItems.map((item) => (
          <li key={item.id}>
            {item.isSectionHeader ? (
              <span>{item.label}</span>
            ) : item.href ? (
              <a
                aria-disabled={item.isDisabled ? "true" : undefined}
                aria-current={item.isSelected ? "page" : undefined}
                href={item.href}
                onClick={item.onClick}
              >
                {item.label}
              </a>
            ) : (
              <button
                aria-disabled={item.isDisabled ? "true" : undefined}
                onClick={item.onClick}
                type="button"
              >
                {item.label}
              </button>
            )}
            {item.nestedNavItems?.map((child) => (
              <a
                key={child.id}
                href={child.href}
                onClick={child.onClick}
                aria-current={child.isSelected ? "page" : undefined}
              >
                {child.label}
              </a>
            ))}
          </li>
        ))}
      </ul>
      {footerComponent}
    </nav>
  ),
}));

const mockUseAuthContext = useAuthContext as jest.MockedFunction<
  typeof useAuthContext
>;
const mockUseCapabilityContext = useCapabilityContext as jest.MockedFunction<
  typeof useCapabilityContext
>;
type AuthUser = ReturnType<typeof useAuthContext>["user"];

function renderSidebarLayout({
  isAuthenticated = true,
  isSuperAdmin = false,
  isReviewerOnly = false,
  ownership = {},
  accessLoading = false,
  accessError = null,
  canAssumeRole = false,
  assumption = null,
  pathname = "/",
  permissions = [],
  signIn = jest.fn(),
  signOut = jest.fn(),
  assumeRole = jest.fn().mockResolvedValue(undefined),
  revertRole = jest.fn().mockResolvedValue(undefined),
  switchToReviewerView = jest.fn().mockResolvedValue(undefined),
  switchToBuilderView = jest.fn().mockResolvedValue(undefined),
  canSwitchReviewerView = false,
  activeView = "builder",
  isReviewer = false,
  user = {
    companyName: "Okta One",
    displayName: "Adam Hochman",
    email: "adam@example.com",
    id: "user-1",
  },
  isNarrowScreen = false,
}: {
  isAuthenticated?: boolean;
  isSuperAdmin?: boolean;
  isReviewerOnly?: boolean;
  ownership?: NonNullable<
    ReturnType<typeof useCapabilityContext>["access"]
  >["ownership"];
  accessLoading?: boolean;
  accessError?: string | null;
  canAssumeRole?: boolean;
  assumption?: {
    active: true;
    role: "owner" | "skill_sme" | "any_user";
    expiresAt: string;
  } | null;
  pathname?: string;
  permissions?: string[];
  signIn?: jest.Mock;
  signOut?: jest.Mock;
  assumeRole?: jest.Mock;
  revertRole?: jest.Mock;
  switchToReviewerView?: jest.Mock;
  switchToBuilderView?: jest.Mock;
  canSwitchReviewerView?: boolean;
  activeView?: "builder" | "reviewer";
  isReviewer?: boolean;
  user?: AuthUser;
  isNarrowScreen?: boolean;
} = {}) {
  mockPathname = pathname;
  mockIsNarrowScreen = isNarrowScreen;
  mockUseAuthContext.mockReturnValue({
    isAuthenticated,
    isLoading: false,
    permissions,
    session: null,
    signIn,
    signOut,
    user,
  });
  mockUseCapabilityContext.mockReturnValue({
    hasStudioRole: true,
    access: isAuthenticated
      ? {
          assumption,
          canAssumeRole,
          email: user?.email ?? "",
          isSuperAdmin,
          isReviewer,
          canSwitchReviewerView,
          activeView,
          ownership,
          policies: {},
        }
      : null,
    error: accessError,
    hasOwnership: jest.fn(),
    isLoading: accessLoading,
    isSuperAdmin,
    isReviewerOnly,
    owns: jest.fn(),
    refresh: jest.fn(),
    assumeRole,
    revertRole,
    switchToReviewerView,
    switchToBuilderView,
    canUsePolicy: jest.fn(() => true),
  });

  return render(
    <SidebarLayout>
      <div>Page content</div>
    </SidebarLayout>,
  );
}

describe("sidebar nav utilities", () => {
  it("filters nested permissions and omits empty groups", () => {
    const group = {
      id: "group",
      label: "Group",
      nestedNavItems: [
        {
          id: "restricted",
          label: "Restricted",
          href: "/restricted",
          groups: ["admin"],
        },
      ],
    };
    expect(
      createVisibleSideNavItems([group], {
        pathname: "/",
        permissions: [],
      }),
    ).toEqual([]);
    expect(
      createVisibleSideNavItems([group], {
        pathname: "/restricted",
        permissions: ["admin"],
      })[0],
    ).toMatchObject({
      isDefaultExpanded: true,
      nestedNavItems: [{ id: "restricted", isSelected: true }],
    });
  });
  it("shows items that require a Super Admin only to Super Admins", () => {
    const adminItem = [
      {
        href: "/admin",
        id: "admin",
        label: "Super Admin",
        requiresSuperAdmin: true,
      },
    ];

    expect(
      createVisibleSideNavItems(adminItem, {
        pathname: "/",
        permissions: [],
      }),
    ).toEqual([]);
    expect(
      createVisibleSideNavItems(adminItem, {
        isSuperAdmin: false,
        pathname: "/",
        permissions: [],
      }),
    ).toEqual([]);
    expect(
      createVisibleSideNavItems(adminItem, {
        isSuperAdmin: true,
        pathname: "/admin",
        permissions: [],
      }),
    ).toMatchObject([{ href: "/admin", id: "admin", isSelected: true }]);
  });

  it("creates non-link nav items for static actions", () => {
    const startIcon = <svg aria-hidden="true" />;

    const items = createVisibleSideNavItems(
      [
        {
          id: "static-action",
          isDisabled: true,
          label: "Static action",
          startIcon,
        },
      ],
      { pathname: "/", permissions: [] },
    );

    expect(items).toEqual([
      {
        id: "static-action",
        isDisabled: true,
        isSelected: false,
        label: "Static action",
        startIcon,
      },
    ]);
    expect(items[0]).not.toHaveProperty("href");
  });

  it("passes an action item's click handler through without making it a link", () => {
    const onClick = jest.fn();

    const [item] = createVisibleSideNavItems(
      [{ id: "action", label: "Action", onClick }],
      { onNavigate: jest.fn(), pathname: "/", permissions: [] },
    );

    expect(item).not.toHaveProperty("href");
    expect(item.onClick).toBe(onClick);
  });

  it("keeps link nav item click handlers optional", () => {
    const startIcon = <svg aria-hidden="true" />;

    const items = createVisibleSideNavItems(
      [
        {
          href: "/tools",
          id: "tools",
          label: "Tools",
          startIcon,
        },
      ],
      { pathname: "/", permissions: [] },
    );

    expect(items[0]).toMatchObject({
      href: "/tools",
      id: "tools",
      isSelected: false,
      label: "Tools",
      onClick: undefined,
    });
  });
});

describe("SidebarLayout collapsed rail", () => {
  const storageKey = "__uiShell-sideNav-isCollapsed";

  beforeEach(() => {
    jest.clearAllMocks();
    mockIsPendoActive = true;
    window.sessionStorage.setItem(storageKey, "true");
  });

  afterEach(() => {
    window.sessionStorage.removeItem(storageKey);
  });

  it("shows an icon rail with labelled links instead of the full nav", () => {
    renderSidebarLayout({ pathname: "/digital-coworkers" });

    const rail = screen.getByRole("navigation", { name: "Main navigation" });
    expect(rail).toHaveAttribute("data-se", "studio-side-nav-rail");
    expect(
      screen.queryByRole("navigation", { name: "Studio navigation" }),
    ).not.toBeInTheDocument();
    expect(
      document.querySelector(
        '[data-se="studio-side-nav-rail-digital-coworkers"]',
      ),
    ).toHaveAttribute("aria-current", "page");
    expect(
      document.querySelector('[data-se="studio-side-nav-rail-tools"]'),
    ).toHaveAttribute("href", "/tools");
    // A group's icon opens its first page and stays selected for every page in it.
    expect(
      document.querySelector('[data-se="studio-side-nav-rail-test-and-eval"]'),
    ).toHaveAttribute("href", "/play");
    // Items without an icon are left to the expanded nav.
    expect(
      document.querySelector('[data-se="studio-side-nav-rail-admin"]'),
    ).toBeNull();
  });

  it.each(["Dashboard", "Digital coworkers", "Tools", "Chat and evals"])(
    "names the %s icon in a tooltip on hover",
    async (label) => {
      renderSidebarLayout();

      fireEvent.mouseOver(screen.getByRole("link", { name: label }));

      expect(await screen.findByRole("tooltip")).toHaveTextContent(label);
    },
  );

  it("navigates from a rail icon through the router", () => {
    renderSidebarLayout();

    fireEvent.click(
      document.querySelector(
        '[data-se="studio-side-nav-rail-tools"]',
      ) as HTMLElement,
    );

    expect(mockRouterPush).toHaveBeenCalledWith("/tools");
  });

  it("selects a group's icon for any of its pages", () => {
    renderSidebarLayout({ pathname: "/datasets" });

    expect(
      document.querySelector('[data-se="studio-side-nav-rail-test-and-eval"]'),
    ).toHaveAttribute("aria-current", "true");
  });

  it("expands back to the full nav and remembers the choice", () => {
    renderSidebarLayout();

    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));

    expect(
      screen.getByRole("navigation", { name: "Studio navigation" }),
    ).toBeInTheDocument();
    expect(window.sessionStorage.getItem(storageKey)).toBe("false");
  });

  it("allows the navigation rail to expand on a narrow screen", () => {
    window.sessionStorage.setItem(storageKey, "false");
    renderSidebarLayout({ isNarrowScreen: true });

    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));

    expect(
      screen.getByRole("navigation", { name: "Studio navigation" }),
    ).toBeInTheDocument();
  });
});

describe("SidebarLayout", () => {
  it.each([
    "/datasets",
    "/eval-new/dataset-experiments/id/questions",
    "/eval-new/experiments/new",
    "/eval-new/experiments/sessions/id",
  ])("selects datasets for %s", (pathname) => {
    renderSidebarLayout({ pathname });
    expect(
      screen.getByRole("link", { name: "Dataset & experiments" }),
    ).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("navigation")).toHaveAttribute(
      "data-collapsible",
      "true",
    );
    expect(screen.getByRole("navigation")).toHaveAttribute(
      "data-persistent",
      "true",
    );
  });
  beforeEach(() => {
    jest.clearAllMocks();
    mockPathname = "/";
    mockIsPendoActive = true;
  });

  it("renders the Odyssey side nav logo and main content landmark", () => {
    renderSidebarLayout();
    expect(
      screen.getByRole("link", { name: "Okta One Studio home" }),
    ).toHaveAttribute("href", "/");

    expect(screen.getByRole("navigation")).toHaveAccessibleName(
      "Studio navigation",
    );
    expect(screen.getByRole("navigation")).toHaveAttribute(
      "data-se",
      "studio-side-nav",
    );
    expect(document.querySelector("#studio-app-shell")).toHaveAttribute(
      "data-se",
      "studio-app-shell",
    );
    expect(document.querySelector("#studio-side-nav-region")).toHaveAttribute(
      "data-se",
      "studio-side-nav-region",
    );
    expect(document.querySelector("#studio-main-content")).toHaveAttribute(
      "data-se",
      "studio-main-content",
    );
    expect(document.querySelector("#studio-side-nav-brand")).toHaveAttribute(
      "data-se",
      "studio-side-nav-brand",
    );
    expect(
      document.querySelector('[data-se="studio-side-nav-brand-image"]'),
    ).toHaveAttribute("src", "/branding/okta-branding.svg");
    expect(document.querySelector("#studio-side-nav-brand")).toHaveAttribute(
      "data-sx",
      expect.stringContaining('"maxInlineSize":"18.125rem"'),
    );
    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.getByRole("main")).toHaveTextContent("Page content");
    expect(document.querySelector("#studio-side-nav-footer")).toHaveAttribute(
      "data-se",
      "studio-side-nav-footer",
    );
    expect(
      document.querySelector("#studio-side-nav-user-popover"),
    ).toHaveAttribute("data-se", "studio-side-nav-user-popover");
    expect(
      document.querySelector("#studio-side-nav-user-popover-header"),
    ).toHaveAttribute("data-se", "studio-side-nav-user-popover-header");
    expect(
      document.querySelector("#studio-side-nav-user-popover-actions"),
    ).toHaveAttribute("data-se", "studio-side-nav-user-popover-actions");
  });

  it("resets the main content scroll position when the route changes", () => {
    const view = renderSidebarLayout({ pathname: "/play" });
    const mainContent = screen.getByRole("main");
    mainContent.scrollTop = 240;

    mockPathname = "/coworker-skills";
    view.rerender(
      <SidebarLayout>
        <div>Page content</div>
      </SidebarLayout>,
    );

    expect(mainContent.scrollTop).toBe(0);
  });

  it("shows only agent testing navigation for reviewer-only users", () => {
    renderSidebarLayout({ isReviewerOnly: true, pathname: "/play" });

    expect(
      screen.getByRole("link", { name: "Chat with coworker skills" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Expert Agents" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Tools" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Dataset & experiments" }),
    ).not.toBeInTheDocument();
  });

  it("hides the Super Admin console link from everyone else", () => {
    renderSidebarLayout();

    expect(
      screen.queryByRole("link", { name: "Super Admin" }),
    ).not.toBeInTheDocument();
  });

  it("gives Super Admins a Super Admin console link in its own section", () => {
    renderSidebarLayout({ isSuperAdmin: true });

    expect(screen.getByRole("link", { name: "Super Admin" })).toHaveAttribute(
      "href",
      "/admin",
    );
  });

  it("renders the default visible Studio nav items", () => {
    renderSidebarLayout();

    expect(screen.getByRole("link", { name: "Dashboard" })).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Digital coworkers" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Coworker Skills" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Tools" })).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Data" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Dataset & experiments" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Toolkit")).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "Chat" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Manage")).not.toBeInTheDocument();
    expect(screen.queryByText("More")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Groups" })).toBeNull();
  });

  it("shows Quick start guide as the last toolkit item, below Observability", () => {
    renderSidebarLayout({ permissions: [UDP_RAG_ADMIN_GROUP] });

    const labels = Array.from(
      screen.getByRole("navigation").querySelectorAll("li"),
      (item) => item.textContent,
    );
    expect(labels.at(-1)).toBe("Quick start guide");
    expect(labels.indexOf("Observability")).toBeLessThan(
      labels.indexOf("Quick start guide"),
    );
  });

  it("renders Quick start guide as a button that does not navigate", () => {
    renderSidebarLayout();

    fireEvent.click(screen.getByRole("button", { name: "Quick start guide" }));

    expect(mockRouterPush).not.toHaveBeenCalled();
  });

  it("hides Quick start guide while Pendo is off", () => {
    mockIsPendoActive = false;
    renderSidebarLayout();

    expect(
      screen.queryByRole("button", { name: "Quick start guide" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Observability" }),
    ).toBeInTheDocument();
  });

  it("does not show Quick start guide to reviewer-only users", () => {
    renderSidebarLayout({ isReviewerOnly: true });

    expect(
      screen.queryByRole("button", { name: "Quick start guide" }),
    ).not.toBeInTheDocument();
  });

  it("uses Next routing for side nav clicks", () => {
    renderSidebarLayout();

    fireEvent.click(screen.getByRole("link", { name: "Tools" }));

    expect(mockRouterPush).toHaveBeenCalledWith("/tools");
  });

  it("navigates home through Next routing when the logo is clicked", () => {
    renderSidebarLayout({ pathname: "/datasets" });
    fireEvent.click(screen.getByRole("link", { name: "Okta One Studio home" }));
    expect(mockRouterPush).toHaveBeenCalledWith("/");
  });

  it("does not refresh when the selected side nav item is clicked", () => {
    renderSidebarLayout({ pathname: "/coworker-skills" });

    fireEvent.click(screen.getByRole("link", { name: "Coworker Skills" }));

    expect(mockRouterRefresh).not.toHaveBeenCalled();
    expect(mockRouterPush).not.toHaveBeenCalled();
  });

  it("prefetches focused routes without eagerly prefetching every destination", () => {
    const now = jest.spyOn(Date, "now").mockReturnValue(100_000);
    renderSidebarLayout();
    const tools = screen.getByRole("link", { name: "Tools" });
    expect(mockRouterPrefetch).not.toHaveBeenCalled();
    fireEvent.pointerOver(tools);
    fireEvent.focus(tools);
    expect(
      mockRouterPrefetch.mock.calls.filter(([href]) => href === "/tools"),
    ).toHaveLength(1);
    now.mockReturnValue(120_001);
    fireEvent.focus(tools);
    expect(
      mockRouterPrefetch.mock.calls.filter(([href]) => href === "/tools"),
    ).toHaveLength(2);
    now.mockRestore();
  });

  it.each([{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }])(
    "preserves browser modified clicks: %j",
    (modifiers) => {
      renderSidebarLayout();
      fireEvent.click(screen.getByRole("link", { name: "Tools" }), modifiers);
      expect(mockRouterPush).not.toHaveBeenCalled();
    },
  );

  it("shows Unstructured Data for all authenticated users without group restrictions", () => {
    renderSidebarLayout();

    expect(
      screen.getByRole("link", { name: "Unstructured Data" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "TEST UDP RAG" }),
    ).not.toBeInTheDocument();
  });

  it("shows TEST UDP RAG for UDP RAG admin group members", () => {
    renderSidebarLayout({
      isSuperAdmin: false,
      permissions: [UDP_RAG_ADMIN_GROUP],
    });

    expect(
      screen.getByRole("link", { name: "TEST UDP RAG" }),
    ).toBeInTheDocument();
  });

  it("hides TEST UDP RAG for a super admin not in the admin group", () => {
    renderSidebarLayout({
      isSuperAdmin: true,
      permissions: [],
    });

    expect(
      screen.getByRole("link", { name: "Unstructured Data" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "TEST UDP RAG" }),
    ).not.toBeInTheDocument();
  });

  it("selects Dashboard only on the root route", () => {
    renderSidebarLayout({ pathname: "/" });

    expect(screen.getByRole("link", { current: "page" })).toHaveTextContent(
      "Dashboard",
    );
  });

  it("selects parent nav items for nested routes", () => {
    renderSidebarLayout({ pathname: "/coworker-skills/create" });

    expect(screen.getByRole("link", { current: "page" })).toHaveTextContent(
      "Coworker Skills",
    );
  });

  it("selects Digital coworkers on its list route", () => {
    renderSidebarLayout({ pathname: "/digital-coworkers" });

    expect(screen.getByRole("link", { current: "page" })).toHaveTextContent(
      "Digital coworkers",
    );
  });

  it("does not select Coworker Skills for the hidden new route", () => {
    renderSidebarLayout({ pathname: "/coworker-skills-new" });

    expect(screen.queryByRole("link", { current: "page" })).toBeNull();
  });

  it.each([
    { isSuperAdmin: true, ownership: {}, role: "Super Admin" },
    {
      isSuperAdmin: true,
      ownership: { skill: ["skill-1"] },
      role: "Super Admin",
    },
    { isSuperAdmin: false, ownership: { skill: ["skill-1"] }, role: "Owner" },
    {
      isSuperAdmin: false,
      ownership: { udp_data_source: ["source-1"] },
      role: "Owner",
    },
  ])("shows the assigned role: $role ($ownership)", ({ role, ...options }) => {
    renderSidebarLayout(options);
    expect(
      screen.getByRole("button", { name: new RegExp(`Adam Hochman.*${role}`) }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Administrator")).not.toBeInTheDocument();
  });

  it.each([
    {},
    { ownership: { skill: [] } },
    { isSuperAdmin: true, accessLoading: true },
    { isSuperAdmin: true, accessError: "Access request failed" },
    { isAuthenticated: false, isSuperAdmin: true },
  ])("does not claim a role when it is unavailable: %j", (options) => {
    renderSidebarLayout(options);
    expect(screen.queryByText("Super Admin")).not.toBeInTheDocument();
    expect(screen.queryByText("Owner")).not.toBeInTheDocument();
    expect(screen.queryByText("Administrator")).not.toBeInTheDocument();
  });

  it("renders the user profile footer action", () => {
    renderSidebarLayout();

    expect(
      screen.getByRole("button", { name: /Adam Hochman/ }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", {
        name: /Adam Hochman/,
      }).parentElement?.parentElement,
    ).toHaveAttribute("data-sx", expect.stringContaining("inlineSize"));
    expect(
      screen.getByRole("button", { name: "Sign Out" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("link", { name: "My Settings" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Clear local data" }),
    ).not.toBeInTheDocument();
  });

  it("shows role assumption only when the server capability enables it", () => {
    const { rerender } = renderSidebarLayout({ isSuperAdmin: true });
    expect(
      screen.queryByRole("button", { name: "Assume role..." }),
    ).not.toBeInTheDocument();

    mockUseCapabilityContext.mockReturnValue({
      ...mockUseCapabilityContext.mock.results.at(-1)!.value,
      access: {
        assumption: null,
        canAssumeRole: true,
        email: "adam@example.com",
        isSuperAdmin: true,
        ownership: {},
        policies: {},
      },
    });
    rerender(
      <SidebarLayout>
        <div>Page content</div>
      </SidebarLayout>,
    );
    expect(
      screen.getByRole("button", { name: "Assume role..." }),
    ).toBeInTheDocument();
  });

  it("assumes one of the fixed roles from the profile menu", async () => {
    const assumeRole = jest.fn().mockResolvedValue(undefined);
    renderSidebarLayout({
      canAssumeRole: true,
      isSuperAdmin: true,
      assumeRole,
    });

    fireEvent.click(screen.getByRole("button", { name: "Assume role..." }));
    fireEvent.click(screen.getByRole("radio", { name: "Skill SME" }));
    fireEvent.click(screen.getByRole("button", { name: "Assume role" }));

    await waitFor(() => expect(assumeRole).toHaveBeenCalledWith("skill_sme"));
    expect(mockReloadPage).not.toHaveBeenCalled();
  });

  it("offers Owner, Skill SME and Any authenticated user, but not Admin", () => {
    renderSidebarLayout({ canAssumeRole: true, isSuperAdmin: true });

    fireEvent.click(screen.getByRole("button", { name: "Assume role..." }));

    expect(
      screen.getAllByRole("radio").map((radio) => radio.getAttribute("value")),
    ).toEqual(["owner", "skill_sme", "any_user"]);
    expect(screen.getByRole("radio", { name: "Owner" })).toBeInTheDocument();
    expect(
      screen.getByRole("radio", { name: "Skill SME" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("radio", { name: "Any authenticated user" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "Admin" })).toBeNull();
    expect(screen.queryByRole("radio", { name: "Super Admin" })).toBeNull();
  });

  it("assumes the Owner role", async () => {
    const assumeRole = jest.fn().mockResolvedValue(undefined);
    renderSidebarLayout({
      canAssumeRole: true,
      isSuperAdmin: true,
      assumeRole,
    });

    fireEvent.click(screen.getByRole("button", { name: "Assume role..." }));
    fireEvent.click(screen.getByRole("radio", { name: "Owner" }));
    fireEvent.click(screen.getByRole("button", { name: "Assume role" }));

    await waitFor(() => expect(assumeRole).toHaveBeenCalledWith("owner"));
  });

  it("labels an assumed Owner as Acting as Owner", () => {
    renderSidebarLayout({
      assumption: {
        active: true,
        role: "owner",
        expiresAt: "2026-09-26T17:00:00Z",
      },
      canAssumeRole: true,
      ownership: { skill: ["skill-1"] },
    });

    expect(
      screen.getByRole("button", { name: /Adam Hochman.*Acting as Owner/ }),
    ).toBeInTheDocument();
  });

  it("returns an assumed user to their Super Admin identity", async () => {
    const revertRole = jest.fn().mockResolvedValue(undefined);
    renderSidebarLayout({
      assumption: {
        active: true,
        role: "skill_sme",
        expiresAt: "2026-09-26T17:00:00Z",
      },
      canAssumeRole: true,
      revertRole,
    });

    expect(
      screen.getByRole("button", {
        name: /Adam Hochman.*Acting as Skill SME/,
      }),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Return to Super Admin" }),
    );

    await waitFor(() => expect(revertRole).toHaveBeenCalledTimes(1));
    expect(mockReloadPage).not.toHaveBeenCalled();
  });

  it("switches a dual-role Builder to Reviewer view", async () => {
    const switchToReviewerView = jest.fn().mockResolvedValue(undefined);
    renderSidebarLayout({
      activeView: "builder",
      canSwitchReviewerView: true,
      isSuperAdmin: true,
      isReviewer: true,
      ownership: { skill: ["skill-1"] },
      switchToReviewerView,
    });

    expect(
      screen.getByRole("button", { name: /Adam Hochman.*Builder/ }),
    ).toBeVisible();

    fireEvent.click(
      screen.getByRole("button", { name: "Switch to Reviewer view" }),
    );

    await waitFor(() => expect(switchToReviewerView).toHaveBeenCalledTimes(1));
    expect(mockReloadPage).not.toHaveBeenCalled();
  });

  it("switches an active Reviewer view back to Builder", async () => {
    const switchToBuilderView = jest.fn().mockResolvedValue(undefined);
    renderSidebarLayout({
      activeView: "reviewer",
      canSwitchReviewerView: true,
      isSuperAdmin: true,
      isReviewer: true,
      isReviewerOnly: true,
      switchToBuilderView,
    });

    expect(
      screen.getByRole("button", { name: /Adam Hochman.*Reviewer/ }),
    ).toBeVisible();

    fireEvent.click(
      screen.getByRole("button", { name: "Switch to Builder view" }),
    );

    await waitFor(() => expect(switchToBuilderView).toHaveBeenCalledTimes(1));
    expect(mockReloadPage).not.toHaveBeenCalled();
  });

  it.each([
    { isReviewer: false, ownership: { skill: ["skill-1"] } },
    { isReviewer: true, ownership: {} },
  ])("does not show view switching to a single-role user", (access) => {
    renderSidebarLayout(access);

    expect(
      screen.queryByRole("button", {
        name: /Switch to (Reviewer|Builder) view/,
      }),
    ).not.toBeInTheDocument();
  });

  it("signs out authenticated users from the footer menu", async () => {
    const signOut = jest.fn().mockResolvedValue(undefined);
    renderSidebarLayout({ signOut });

    fireEvent.click(screen.getByRole("button", { name: "Sign Out" }));

    await waitFor(() => expect(signOut).toHaveBeenCalledTimes(1));
  });

  it("shows signing out while the footer sign-out action is pending", async () => {
    let resolveSignOut: () => void = () => undefined;
    const signOut = jest.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveSignOut = resolve;
        }),
    );
    renderSidebarLayout({ signOut });

    fireEvent.click(screen.getByRole("button", { name: "Sign Out" }));

    expect(
      await screen.findByRole("button", { name: "Signing out..." }),
    ).toBeInTheDocument();
    resolveSignOut();
    await waitFor(() => expect(signOut).toHaveBeenCalledTimes(1));
  });

  it("does not start another sign-out while one is pending", async () => {
    let resolveSignOut: () => void = () => undefined;
    const signOut = jest.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveSignOut = resolve;
        }),
    );
    renderSidebarLayout({ signOut });

    fireEvent.click(screen.getByRole("button", { name: "Sign Out" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Signing out..." }),
    );

    expect(signOut).toHaveBeenCalledTimes(1);
    resolveSignOut();
    await waitFor(() => expect(signOut).toHaveBeenCalledTimes(1));
  });

  it("signs in unauthenticated users from the footer menu", async () => {
    const signIn = jest.fn().mockResolvedValue(undefined);
    renderSidebarLayout({ isAuthenticated: false, signIn, user: null });

    expect(screen.getByRole("button", { name: /Guest/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => expect(signIn).toHaveBeenCalledTimes(1));
  });

  it("falls back to email-derived profile initials when display name is unavailable", () => {
    renderSidebarLayout({
      user: {
        companyName: "Okta One",
        displayName: "",
        email: "uma.brown@example.com",
        id: "user-2",
      },
    });

    expect(screen.getByText("UB")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /uma.brown/ }),
    ).toBeInTheDocument();
  });

  it("trims whitespace-only display names before rendering profile details", () => {
    renderSidebarLayout({
      user: {
        companyName: "Okta One",
        displayName: "   ",
        email: "uma.brown@example.com",
        id: "user-2",
      },
    });

    expect(screen.getByText("UB")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "uma.brown" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /uma.brown/ }),
    ).toBeInTheDocument();
  });

  it("uses a scrollable right-side application canvas", () => {
    renderSidebarLayout();

    expect(screen.getByRole("main")).toHaveAttribute(
      "data-sx",
      expect.stringContaining('"overflow":"auto"'),
    );
    expect(screen.getByRole("main")).toHaveAttribute(
      "data-sx",
      expect.stringContaining('"height":"100vh"'),
    );
  });
});
