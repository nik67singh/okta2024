import React from "react";
import {
  act,
  fireEvent,
  render,
  screen,
  within,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Menu as MuiMenu } from "@mui/material";

import { ResourceDetailsDrawer } from "@/components/common/details-drawer";
import { ListingPageTemplate } from "@/components/common/listing";
import { apiClient, StudioApiError, type SkillResponse } from "@/lib/apiClient";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { SKILL_STATUS_VALUES } from "@/types/studio-status";
import { SkillsDashboard } from "./skills-dashboard-new";

jest.mock("@mui/material", () => ({
  ...jest.requireActual("@mui/material"),
  Menu: jest.fn(({ open, MenuListProps, children }) =>
    open ? (
      <div
        role="menu"
        {...MenuListProps}
      >
        {children}
      </div>
    ) : null,
  ),
}));

jest.mock("./skills-dashboard-new/ExpertAgentUtterances", () => ({
  ExpertAgentUtterances: ({
    skill,
    isExpanded,
  }: {
    skill: SkillResponse;
    isExpanded: boolean;
  }) => {
    const { Accordion } = jest.requireMock("@okta/odyssey-react-mui");
    return (
      <Accordion
        isDefaultExpanded={isExpanded}
        label={`Utterances (${skill.utterances?.length ?? 0})`}
      >
        {skill.utterances?.map((row) => (
          <p key={row.utterance_id}>{row.utterance_text}</p>
        ))}
      </Accordion>
    );
  },
}));

// The clone action's onSuccess calls useQueryClient() to invalidate the dashboard's
// list query — matching how the real app root wires ReactQueryProvider, and the same
// pattern skill-card.test.tsx uses for the same hook. A fresh client per render so
// query state never leaks between tests.
function renderDashboard() {
  const queryClient = new QueryClient();
  return render(<SkillsDashboard />, {
    wrapper: ({ children }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    ),
  });
}

const mockPush = jest.fn();
const mockPrefetch = jest.fn();
const mockReplace = jest.fn();
const mockBack = jest.fn();
let mockSkillId: string | undefined;
const detailId = "fa977045-4f07-4a18-8b63-264ff9f09f0b";
let mockSearchParams = new URLSearchParams();

jest.mock("@mui/material/Tooltip", () => ({
  __esModule: true,
  default: function MockMuiTooltip({ children, title }: any) {
    const React = jest.requireActual("react");
    const [isOpen, setIsOpen] = React.useState(false);
    const child = React.Children.only(children);

    return React.cloneElement(child, {
      onMouseEnter: (event: React.MouseEvent) => {
        child.props.onMouseEnter?.(event);
        setIsOpen(true);
      },
      onMouseLeave: (event: React.MouseEvent) => {
        child.props.onMouseLeave?.(event);
        setIsOpen(false);
      },
      children: (
        <>
          {child.props.children}
          {isOpen ? <span role="tooltip">{title}</span> : null}
        </>
      ),
    });
  },
}));

jest.mock("next/navigation", () => ({
  usePathname: () => "/coworker-skills",
  useParams: () => ({ skill_id: mockSkillId }),
  useRouter: () => ({
    prefetch: mockPrefetch,
    push: mockPush,
    replace: mockReplace,
    back: mockBack,
  }),
  useSearchParams: () => mockSearchParams,
}));

jest.mock("@/providers/Auth", () => ({
  useAuthContext: jest.fn(),
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

jest.mock("@/lib/apiClient", () => ({
  StudioApiError: jest.requireActual("@/lib/studioApi/studioFetch")
    .StudioApiError,
  apiClient: {
    collections: { useList: jest.fn(() => ({})), getSourceIds: jest.fn() },
    rag: {
      useGetCollection: jest.fn(() => ({})),
      useListDataSources: jest.fn(() => ({})),
    },
    skills: {
      checkCollisions: jest.fn(),
      get: jest.fn(),
      useClone: jest.fn(),
      useUpdate: jest.fn(() => ({ update: jest.fn(), isPending: false })),
      useDeactivate: jest.fn(() => ({
        deactivate: jest.fn(),
        isPending: false,
      })),
      useMakeDraft: jest.fn(() => ({ makeDraft: jest.fn(), isPending: false })),
      useGet: jest.fn(),
      useList: jest.fn(),
      useListCategories: jest.fn(),
      usePrompt: jest.fn(),
    },
  },
}));

jest.mock("sonner", () => ({
  Toaster: () => null,
  toast: { error: jest.fn(), success: jest.fn() },
}));

jest.mock("@okta/odyssey-react-mui/labs", () => ({
  DataView: () => null,
}));

jest.mock("@okta/odyssey-react-mui/icons", () => ({
  CloseIcon: () => <span aria-hidden="true" />,
  MoreIcon: () => <span aria-hidden="true" />,
}));

jest.mock("@okta/odyssey-react-mui", () => {
  const odysseyTranslate = (key: string, values?: Record<string, string>) => {
    const translations = jest.requireActual("@/locales/en.json") as Record<
      string,
      string
    >;
    const translatedText = translations[key] ?? key;

    return Object.entries(values ?? {}).reduce(
      (translated, [valueKey, value]) =>
        translated.replace(`{{${valueKey}}}`, value),
      translatedText,
    );
  };

  return {
    Dialog: ({
      isOpen,
      title,
      children,
      primaryCallToActionComponent,
      secondaryCallToActionComponent,
    }: any) =>
      isOpen ? (
        <section
          role="dialog"
          aria-label={title}
        >
          {children}
          {primaryCallToActionComponent}
          {secondaryCallToActionComponent}
        </section>
      ) : null,
    Button: ({
      label,
      ariaLabel,
      startIcon,
      onClick,
      isDisabled,
      id,
      ariaControls,
      ariaExpanded,
      ariaHasPopup,
    }: any) => (
      <button
        aria-label={ariaLabel}
        id={id}
        aria-controls={ariaControls}
        aria-expanded={ariaExpanded}
        aria-haspopup={ariaHasPopup}
        disabled={isDisabled}
        onClick={onClick}
      >
        {startIcon}
        {label}
      </button>
    ),
    Accordion: ({ children, label, isDefaultExpanded = false }: any) => {
      const [isExpanded, setIsExpanded] =
        React.useState<boolean>(isDefaultExpanded);

      return (
        <section>
          <button
            aria-expanded={isExpanded}
            onClick={() => setIsExpanded((current) => !current)}
            type="button"
          >
            {label}
          </button>
          {isExpanded ? <div>{children}</div> : null}
        </section>
      );
    },
    Box: ({
      children,
      component: Component = "div",
      sx: _sx,
      testId,
      ...props
    }: any) => (
      <Component
        data-testid={testId}
        {...props}
      >
        {children}
      </Component>
    ),
    Callout: ({
      children,
      role = "status",
      text,
      title,
      linkText,
      onLinkClick,
    }: any) => (
      <div role={role}>
        {title ? <strong>{title}</strong> : null}
        {text ?? children}
        {linkText && <button onClick={onLinkClick}>{linkText}</button>}
      </div>
    ),
    CircularProgress: ({ ariaLabel }: any) => <div aria-label={ariaLabel} />,
    Link: ({ children, href, onClick, target, rel, ariaLabel }: any) => (
      <a
        aria-label={ariaLabel}
        target={target}
        rel={rel}
        href={href}
        onClick={onClick}
      >
        {children}
      </a>
    ),
    MenuButton: ({ children, buttonLabel, isDisabled }: any) => {
      const [isOpen, setIsOpen] = React.useState(false);
      if (!buttonLabel) return <div>{children}</div>;
      return (
        <>
          <button
            disabled={isDisabled}
            onClick={() => setIsOpen(!isOpen)}
          >
            {buttonLabel}
          </button>
          {isOpen ? children : null}
        </>
      );
    },
    MenuItem: ({ children, isDisabled, onClick }: any) => (
      <button
        disabled={isDisabled}
        onClick={onClick}
      >
        {children}
      </button>
    ),
    Paragraph: ({ children }: any) => <p>{children}</p>,
    Stack: ({ children }: any) => <div>{children}</div>,
    Status: ({ label }: any) => <span>{label}</span>,
    Support: ({ children }: any) => <strong>{children}</strong>,
    Tag: ({ label }: any) => <span>{label}</span>,
    odysseyTranslate,
  };
});

jest.mock("@/components/common/details-drawer", () => ({
  ResourceDetailsDrawer: jest.fn(
    ({
      isOpen,
      loadingState,
      primaryAction,
      renderDetails,
      secondaryAction,
      secondaryActionComponent,
      tertiaryAction,
      source,
      title,
      subtitle,
      errorState,
    }) => {
      if (!isOpen) return null;

      const state = {
        data: source.data,
        isError: source.isError,
        isLoading: source.isLoading || source.isFetching,
      };
      const resolvedTitle = typeof title === "function" ? title(state) : title;

      return (
        <aside
          aria-label="Coworker skill details"
          role="dialog"
        >
          <h2>{resolvedTitle}</h2>
          <header>
            {typeof subtitle === "function" ? subtitle(state) : subtitle}
          </header>
          {state.isLoading
            ? (loadingState ?? <div role="status">Loading</div>)
            : state.isError
              ? errorState(state)
              : source.data
                ? renderDetails(source.data, state)
                : null}
          {tertiaryAction ? (
            <button onClick={tertiaryAction.onClick}>
              {tertiaryAction.label}
            </button>
          ) : null}
          {secondaryActionComponent}
          {primaryAction ? (
            <button
              disabled={primaryAction.isDisabled}
              onClick={primaryAction.onClick}
            >
              {primaryAction.label}
            </button>
          ) : null}
          {secondaryAction ? (
            <button onClick={secondaryAction.onClick}>
              {secondaryAction.label}
            </button>
          ) : null}
        </aside>
      );
    },
  ),
}));

jest.mock("@/components/common/listing", () => ({
  PlainTextTooltip: function MockPlainTextTooltip({ children, text }: any) {
    const [isOpen, setIsOpen] = React.useState(false);

    return (
      <div
        onMouseEnter={() => setIsOpen(true)}
        onMouseLeave={() => setIsOpen(false)}
      >
        {children}
        {isOpen ? <span role="tooltip">{text}</span> : null}
      </div>
    );
  },
  ListingPageTemplate: jest.fn((props) => {
    const result = props.source.useList(props.source.options);
    const rows = result.data ? props.source.selectRows(result.data) : [];
    const title =
      typeof props.title === "function" ? props.title(rows) : props.title;
    const isEmpty = !result.isLoading && rows.length === 0;

    return (
      <section data-testid="listing-template">
        <h1>{title}</h1>
        <p>{props.description}</p>
        {props.primaryAction && <button>{props.primaryAction.label}</button>}
        {props.notice}
        {isEmpty && props.emptyState ? (
          <div>
            <h2>{props.emptyState.title}</h2>
            <p>{props.emptyState.description}</p>
            {props.emptyState.primaryAction ? (
              <button onClick={props.emptyState.primaryAction.onClick}>
                {props.emptyState.primaryAction.label}
              </button>
            ) : null}
          </div>
        ) : null}
        {rows.map((row: any) => (
          <article
            data-testid={`row-${row.skill_id}`}
            key={row.skill_id}
          >
            {props.columns.map((column: any) => (
              <div key={column.id}>
                {column.renderCell
                  ? column.renderCell(row)
                  : String(column.accessor?.(row) ?? "")}
              </div>
            ))}
            <div data-testid={`row-actions-${row.skill_id}`}>
              {props.rowActionButtons?.(row)}
              {props.rowActionMenuItems?.(row)}
            </div>
          </article>
        ))}
      </section>
    );
  }),
}));

const mockUseAuthContext = useAuthContext as jest.MockedFunction<
  typeof useAuthContext
>;
const mockUseCapabilityContext = useCapabilityContext as jest.MockedFunction<
  typeof useCapabilityContext
>;
const mockUseClone = apiClient.skills.useClone as jest.Mock;
const mockUseList = apiClient.skills.useList as jest.Mock;
const mockUseGet = apiClient.skills.useGet as jest.Mock;
const mockUseUpdate = apiClient.skills.useUpdate as jest.Mock;
const mockGetSkill = apiClient.skills.get as jest.Mock;
const mockCheckCollisions = apiClient.skills.checkCollisions as jest.Mock;
const mockUseListCategories = apiClient.skills.useListCategories as jest.Mock;
const mockUsePrompt = apiClient.skills.usePrompt as jest.Mock;
const mockListingPageTemplate = ListingPageTemplate as jest.Mock;
const mockResourceDetailsDrawer = ResourceDetailsDrawer as jest.Mock;

// `status` is a plain string so padded, legacy and unknown values from the API can be exercised.
const createSkill = (
  skillId: string,
  skillName: string,
  overrides: Omit<Partial<SkillResponse>, "status"> & {
    status?: string | null;
  } = {},
) =>
  ({
    created_at: "2026-01-01T00:00:00Z",
    created_by: "creator@example.com",
    skill_description: `${skillName} description`,
    skill_id: skillId,
    skill_name: skillName,
    status: "draft",
    tools: [],
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  }) as SkillResponse;

const skills: SkillResponse[] = [
  createSkill("skill-1", "Owned Skill", {
    category_display_name: "Kota",
    category_name: "Support",
    escalation_rule: {
      rules: [
        {
          action_type: "Create fulfillment ticket",
          injected_params: {
            category: "Hardware",
            impact: "2",
            urgency: "2",
          },
          name: "physical_hardware_failure",
          response_message:
            "Route hardware failures to the fulfillment workflow.",
          tool_id: "99b6d03b-10aa-408c-8d20-7a98529730b3",
          topics: [
            "physically damaged, broken, or non-functioning hardware",
            "a lost or stolen company device",
          ],
        },
      ],
    },
    guardrail_config: {
      blocked_topics: ["Payment card data", "Payroll disputes"],
    },
    last_updated_by: "editor@example.com",
    status: "active",
    system_prompt_name: "Support routing prompt",
    tools: [
      { tool_id: "slack", tool_name: "Slack" },
      { tool_id: "jira", tool_name: "Jira" },
      { tool_id: "servicenow", tool_name: "ServiceNow" },
    ],
    utterances: [
      {
        utterance_id: "utterance-1",
        utterance_text: "How do I reset my password?",
      },
    ],
  }),
  createSkill("skill-2", "Unowned Skill", {
    category_display_name: "Journey",
    category_name: "Finance",
  }),
];

describe("SkillsDashboard", () => {
  beforeEach(() => {
    global.ResizeObserver = jest.fn(() => ({
      observe: jest.fn(),
      disconnect: jest.fn(),
      unobserve: jest.fn(),
    }));
    mockSkillId = undefined;
    mockSearchParams = new URLSearchParams();
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams();
    mockUseAuthContext.mockReturnValue({
      isLoading: false,
      isAuthenticated: true,
      session: null,
      user: null,
      permissions: [],
      signIn: jest.fn(),
      signOut: jest.fn(),
    } as any);
    mockUseList.mockReturnValue({
      data: skills,
      isLoading: false,
      refetch: jest.fn(),
    });
    mockUseGet.mockImplementation((_params, options) => ({
      data: options.enabled ? mockUseList().data?.[0] : undefined,
      isLoading: false,
      isFetching: false,
      isError: false,
      refetch: jest.fn(),
    }));
    mockUseListCategories.mockReturnValue({
      data: [
        {
          category_id: "category-support",
          category_name: "Support",
          display_name: "Kota",
        },
        {
          category_id: "category-finance",
          category_name: "Finance",
          display_name: "Journey",
        },
        {
          category_id: "category-legal",
          category_name: "Legal",
          display_name: "Amicus",
        },
      ],
      isLoading: false,
    });
    mockUsePrompt.mockReturnValue({
      data: { prompt: "Use support policy context before answering." },
      isError: false,
      isFetching: false,
      isLoading: false,
    });
    mockUseClone.mockReturnValue({ clone: jest.fn(), isPending: false });
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      // canEditSkillByScope reads its own super-admin/ownership checks off `access`
      // directly (not the `isSuperAdmin`/`owns`/`hasOwnership` functions below, which
      // only back other call sites) — access.isSuperAdmin: true makes it treat any
      // fixture skill_id as owned, matching this default's "owns everything" intent
      // without enumerating every skill_id every test creates. The outer isSuperAdmin
      // mock stays false so callers that branch on it directly still exercise the
      // non-admin path (e.g. the stricter "active skill" super-admin block).
      access: {
        isSuperAdmin: true,
        email: "owner@example.com",
        ownership: {},
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn().mockResolvedValue(undefined),
      isSuperAdmin: false,
      owns: () => true,
      hasOwnership: () => true,
      canUsePolicy: jest.fn(() => true),
    });
  });

  it("does not fetch details when closed, including post-save banner parameters", () => {
    mockSearchParams = new URLSearchParams({
      "agent-name": "Saved agent",
      id: detailId,
      keep: "yes",
    });
    renderDashboard();
    expect(mockUseGet).toHaveBeenLastCalledWith(
      { skillId: "" },
      expect.objectContaining({ enabled: false }),
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(mockReplace).toHaveBeenCalledWith("/coworker-skills?keep=yes");
    expect(screen.getByRole("status")).toHaveTextContent("Saved agent");
  });

  it.each([false, true])(
    "clears drawer feedback during close even with a stale query error: %s",
    (isError) => {
      mockSkillId = detailId;
      const { rerender } = renderDashboard();
      mockSkillId = undefined;
      mockUseGet.mockReturnValue({ isError, isLoading: false });
      rerender(<SkillsDashboard />);

      const props = mockResourceDetailsDrawer.mock.calls.at(-1)?.[0];
      expect(props.isOpen).toBe(false);
      expect(props.source.isError).toBe(false);
      expect(props.source.isLoading).toBe(false);
      expect(props.source.isFetching).toBe(false);
      expect(props.emptyState).toBeDefined();
      const { container } = render(props.emptyState);
      expect(container).toBeEmptyDOMElement();
    },
  );

  it("loads a direct link independently of visible list rows and restores heading focus", async () => {
    mockSkillId = detailId;
    mockSearchParams = new URLSearchParams({ keep: "yes" });
    mockUseList.mockReturnValue({ data: [], isLoading: false });
    mockUseGet.mockReturnValue({
      data: createSkill(detailId, "Direct agent"),
      isLoading: false,
    });
    const { rerender } = renderDashboard();
    expect(mockUseGet).toHaveBeenLastCalledWith(
      { skillId: detailId },
      expect.objectContaining({ enabled: true }),
    );
    const drawer = screen.getByRole("dialog");
    expect(
      within(drawer).getByRole("heading", { name: "Direct agent" }),
    ).toBeVisible();
    fireEvent.click(within(drawer).getByRole("button", { name: "Cancel" }));
    expect(mockReplace).toHaveBeenCalledWith("/coworker-skills?keep=yes", {
      scroll: false,
    });
    expect(mockBack).not.toHaveBeenCalled();
    mockSkillId = undefined;
    rerender(<SkillsDashboard />);
    await waitFor(() =>
      expect(screen.getByRole("heading", { level: 1 })).toHaveFocus(),
    );
  });

  it("preserves query parameters, supports modified links, and closes through history", async () => {
    mockSearchParams = new URLSearchParams({ keep: "a b" });
    mockUseList.mockReturnValue({
      data: [createSkill(detailId, "Linked agent")],
      isLoading: false,
    });
    const { rerender } = renderDashboard();
    const link = screen.getByRole("link", { name: "Linked agent" });
    expect(link).toHaveAttribute(
      "href",
      `/coworker-skills/${detailId}?keep=a+b`,
    );
    // React handles the click first; prevent jsdom's unsupported native navigation after it.
    const preventNativeNavigation = (event: MouseEvent) => {
      expect(event.defaultPrevented).toBe(false);
      event.preventDefault();
    };
    document.addEventListener("click", preventNativeNavigation);
    for (const modifier of ["ctrlKey", "metaKey", "shiftKey", "altKey"]) {
      fireEvent.click(link, { [modifier]: true });
    }
    document.removeEventListener("click", preventNativeNavigation);
    expect(mockPush).not.toHaveBeenCalled();
    fireEvent.click(link);
    expect(mockPush).toHaveBeenCalledWith(
      `/coworker-skills/${detailId}?keep=a+b`,
      { scroll: false },
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    mockSkillId = detailId;
    rerender(<SkillsDashboard />);
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Cancel",
      }),
    );
    expect(mockBack).toHaveBeenCalledTimes(1);
    mockSkillId = undefined;
    rerender(<SkillsDashboard />);
    await waitFor(() => expect(link).toHaveFocus());
    mockSkillId = detailId;
    rerender(<SkillsDashboard />);
    expect(screen.getByRole("dialog")).toBeVisible();
  });

  it("shows loading and disables editing until valid details arrive", () => {
    mockSkillId = detailId;
    mockUseGet.mockReturnValue({ isLoading: true, isFetching: true });
    renderDashboard();
    const drawer = screen.getByRole("dialog");
    expect(within(drawer).getByRole("status")).toBeVisible();
    expect(within(drawer).getByRole("status")).toHaveAccessibleName(
      "Loading coworker skill details...",
    );
    expect(within(drawer).getAllByRole("status")).toHaveLength(1);
    expect(
      within(drawer).queryByRole("progressbar", { hidden: true }),
    ).not.toBeInTheDocument();
    expect(drawer.querySelectorAll(".MuiSkeleton-root").length).toBeGreaterThan(
      0,
    );
    expect(
      within(drawer).getByRole("button", { name: "Submit for review" }),
    ).toBeDisabled();
    expect(within(drawer).getByRole("button", { name: "More" })).toBeDisabled();
  });

  it.each(["draft", "staging", "pending", "active"])(
    "shows the drawer footer actions for %s agents",
    (status) => {
      mockSkillId = detailId;
      mockUseGet.mockReturnValue({
        data: createSkill(detailId, "Footer agent", { status }),
      });
      renderDashboard();
      const panel = within(screen.getByRole("dialog"));
      const footerButtons = panel
        .getAllByRole("button")
        .filter((button) =>
          [
            "Cancel",
            "More",
            "Submit for review",
            "Move to staging",
            "Withdraw from review",
            "Clone coworker skill",
          ].includes(button.textContent ?? ""),
        );
      expect(footerButtons.map((button) => button.textContent)).toEqual([
        "Cancel",
        "More",
        {
          draft: "Move to staging",
          staging: "Submit for review",
          pending: "Withdraw from review",
          active: "Clone coworker skill",
        }[status],
      ]);
      if (status === "draft") {
        expect(
          panel.queryByRole("button", { name: "Clone coworker skill" }),
        ).not.toBeInTheDocument();
      }
      fireEvent.click(panel.getByRole("button", { name: "More" }));
      expect(panel.queryAllByRole("button", { name: "Clone" })).toHaveLength(
        ["staging", "pending", "active"].includes(status) ? 1 : 0,
      );
      expect((MuiMenu as jest.Mock).mock.calls.at(-1)?.[0]).toEqual(
        expect.objectContaining({
          anchorOrigin: { vertical: "top", horizontal: "left" },
          transformOrigin: { vertical: "bottom", horizontal: "left" },
        }),
      );
      expect(panel.getByRole("button", { name: "More" })).toHaveAttribute(
        "aria-expanded",
        "true",
      );
      const withdraw = panel.queryAllByRole("button", {
        name: "Withdraw from review",
      });
      if (status === "pending") {
        // Main footer button plus the "More" menu item.
        expect(withdraw).toHaveLength(2);
        withdraw.forEach((button) => expect(button).toBeEnabled());
        expect(panel.getByRole("button", { name: "Edit" })).toBeDisabled();
      } else {
        expect(withdraw).toHaveLength(0);
      }
      expect(
        panel.queryByRole("button", { name: "Delete" }),
      ).not.toBeInTheDocument();
      fireEvent.click(panel.getByRole("button", { name: "Eval testing" }));
      expect(mockPush).toHaveBeenLastCalledWith("/datasets");
      expect(panel.queryByRole("menu")).not.toBeInTheDocument();
      expect(panel.getByRole("button", { name: "More" })).toHaveAttribute(
        "aria-expanded",
        "false",
      );
      fireEvent.click(panel.getByRole("button", { name: "More" }));
      fireEvent.click(panel.getByRole("button", { name: "Chat" }));
      expect(mockPush).toHaveBeenLastCalledWith(
        `/play?skillId=${encodeURIComponent(detailId)}`,
      );
    },
  );

  describe("deactivated agents (BTGAI-3776)", () => {
    it("labels the row Deactivated and offers no row actions", () => {
      mockUseList.mockReturnValue({
        data: [
          createSkill("retired", "Retired agent", { status: "deactivated" }),
        ],
      });
      renderDashboard();
      const row = within(screen.getByTestId("row-retired"));
      expect(row.getByText("DEACTIVATED")).toBeInTheDocument();
      expect(
        row.queryByRole("button", { name: "Expert agent actions" }),
      ).not.toBeInTheDocument();
    });

    it("keeps the drawer read-only", () => {
      mockSkillId = detailId;
      mockUseGet.mockReturnValue({
        data: createSkill(detailId, "Retired agent", { status: "deactivated" }),
      });
      renderDashboard();
      const panel = within(screen.getByRole("dialog"));
      expect(panel.getByRole("button", { name: "More" })).toBeDisabled();
      // The drawer mock renders every action; the real drawer honors isHidden.
      expect(
        mockResourceDetailsDrawer.mock.calls.at(-1)?.[0].primaryAction,
      ).toEqual(expect.objectContaining({ isDisabled: true, isHidden: true }));
      expect(
        panel.queryByRole("button", { name: "Clone expert agent" }),
      ).not.toBeInTheDocument();
    });

    it("filters on the Deactivated status", () => {
      const retired = createSkill("retired", "Retired agent", {
        status: "deactivated",
      });
      const live = createSkill("live", "Live agent", { status: "active" });
      mockUseList.mockReturnValue({ data: [retired, live] });
      renderDashboard();
      const props = mockListingPageTemplate.mock.calls[0][0];
      const statusFilter = props
        .filters([retired, live])
        .find((filter: any) => filter.id === "status");
      expect(statusFilter.matcher(retired, ["deactivated"])).toBe(true);
      expect(statusFilter.matcher(live, ["deactivated"])).toBe(false);
      expect(statusFilter.matcher(retired, ["staging"])).toBe(false);
    });
  });

  it("keeps More available for non-owners while disabling Edit", () => {
    mockSkillId = detailId;
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: () => false,
      hasOwnership: () => false,
      canUsePolicy: jest.fn(() => true),
    });
    renderDashboard();
    const panel = within(screen.getByRole("dialog"));
    fireEvent.click(panel.getByRole("button", { name: "More" }));
    expect(panel.getByRole("button", { name: "Edit" })).toBeDisabled();
    expect(panel.getByRole("button", { name: "More" })).toBeEnabled();
    panel
      .getAllByRole("button", { name: "Clone" })
      .forEach((button) => expect(button).toBeDisabled());
    expect(panel.getByRole("button", { name: "Add co-owners" })).toBeDisabled();
  });

  describe("promotion to staging", () => {
    const allowEdit = () =>
      mockUseCapabilityContext.mockReturnValue({
        access: {
          isSuperAdmin: true,
          email: "admin@example.com",
          ownership: {},
          policies: {
            "skill:edit": {
              allowed: true,
              filterByOwner: false,
              skillNames: [],
            },
          },
        },
        isLoading: false,
        error: null,
        refresh: jest.fn(),
        isSuperAdmin: true,
        owns: jest.fn(() => true),
        hasOwnership: jest.fn(() => true),
        canUsePolicy: jest.fn(() => true),
      });

    const renderDraftRow = () => {
      allowEdit();
      const update = jest.fn().mockResolvedValue(undefined);
      mockUseUpdate.mockReturnValue({ update, isPending: false });
      mockUseList.mockReturnValue({
        data: [createSkill("skill-draft", "Draft Skill", { status: "draft" })],
        isLoading: false,
        refetch: jest.fn(),
      });
      renderDashboard();
      return update;
    };

    it("asks for acknowledgement before moving a draft to staging", () => {
      const update = renderDraftRow();

      fireEvent.click(
        within(screen.getByTestId("row-skill-draft")).getByRole("button", {
          name: "Move to staging",
        }),
      );

      expect(
        screen.getByRole("dialog", {
          name: "Move the coworker skill to staging?",
        }),
      ).toBeInTheDocument();
      expect(update).not.toHaveBeenCalled();
    });

    const confirmMoveToStaging = () => {
      fireEvent.click(
        within(screen.getByTestId("row-skill-draft")).getByRole("button", {
          name: "Move to staging",
        }),
      );
      fireEvent.click(
        within(
          screen.getByRole("dialog", {
            name: "Move the coworker skill to staging?",
          }),
        ).getByRole("button", { name: "Check and move to staging" }),
      );
    };

    const noCollisions = {
      description_checked: false,
      description_collisions: [],
      utterance_collisions: [],
      utterances_checked: true,
    };

    beforeEach(() => {
      mockGetSkill.mockResolvedValue(
        createSkill("skill-draft", "Draft Skill", {
          status: "draft",
          utterances: [
            { utterance_id: "u-1", utterance_text: "Reset my password" },
          ],
        }),
      );
      mockCheckCollisions.mockResolvedValue(noCollisions);
    });

    it("checks utterances against active, pending, and staging skills before staging", async () => {
      const update = renderDraftRow();

      confirmMoveToStaging();

      await waitFor(() =>
        expect(update).toHaveBeenCalledWith({
          skillId: "skill-draft",
          body: { status: "staging" },
        }),
      );
      expect(mockGetSkill).toHaveBeenCalledWith({ skillId: "skill-draft" });
      expect(mockCheckCollisions).toHaveBeenCalledWith(
        {
          skill_id: "skill-draft",
          statuses: ["active", "pending", "staging"],
          utterances: ["Reset my password"],
        },
        expect.any(AbortSignal),
      );
    });

    it("shows the checking state while the collision check runs", async () => {
      renderDraftRow();
      mockCheckCollisions.mockReturnValue(new Promise(() => {}));

      confirmMoveToStaging();

      const dialog = screen.getByRole("dialog");
      expect(
        await within(dialog).findByText(
          "Checking for utterance collisions. This can take up to a minute, so keep this window open.",
        ),
      ).toBeInTheDocument();
      expect(
        within(dialog).getByRole("button", { name: "Checking…" }),
      ).toBeDisabled();
      expect(
        within(dialog).getByRole("button", { name: "Cancel" }),
      ).toBeEnabled();
    });

    it("blocks staging and shows the collision banner when utterances overlap", async () => {
      const update = renderDraftRow();
      mockCheckCollisions.mockResolvedValue({
        ...noCollisions,
        utterance_collisions: [
          {
            matched_skill_id: "skill-active",
            matched_skill_name: "Active Skill",
            matched_utterance: "Reset my password",
            similarity: 0.92,
            utterance: "Reset my password",
          },
        ],
      });

      confirmMoveToStaging();

      const alert = await screen.findByRole("alert");
      expect(alert).toHaveTextContent(
        "Can't move to staging: utterance collision found",
      );
      expect(alert).toHaveTextContent(
        "This skill shares utterances with an active, pending, or staging skill. Resolve the overlaps, then move it to staging again.",
      );
      expect(alert).toHaveTextContent(
        "To move it to staging, contact the Platform team. Slack channel: okta-one-studio",
      );
      expect(
        within(alert).getByRole("link", { name: "okta-one-studio" }),
      ).toHaveAttribute(
        "href",
        "https://okta.enterprise.slack.com/archives/C0C9PCGGLAV",
      );
      expect(update).not.toHaveBeenCalled();
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      fireEvent.click(
        within(alert).getByRole("button", { name: "Run utterance collision" }),
      );
      expect(mockPush).toHaveBeenCalledWith(
        "/coworker-skills/skill-draft/edit?step=set-utterances",
      );
    });

    it("allows staging when every overlap is at or below 70% similarity", async () => {
      const update = renderDraftRow();
      mockCheckCollisions.mockResolvedValue({
        ...noCollisions,
        utterance_collisions: [
          {
            matched_skill_id: "skill-active",
            matched_skill_name: "Active Skill",
            matched_utterance: "Reset my password",
            similarity: 0.55,
            utterance: "Reset my password",
          },
        ],
      });

      confirmMoveToStaging();

      await waitFor(() =>
        expect(update).toHaveBeenCalledWith({
          skillId: "skill-draft",
          body: { status: "staging" },
        }),
      );
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });

    it("clears a stale submit-for-review error when staging is attempted", () => {
      renderDraftRow();
      const { onError } = mockUseUpdate.mock.calls.at(-1)![0];
      act(() => {
        onError(new Error("conflict"), { body: { status: "pending" } });
      });
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Failed to submit the coworker skill for review",
      );

      fireEvent.click(
        within(screen.getByTestId("row-skill-draft")).getByRole("button", {
          name: "Move to staging",
        }),
      );

      expect(
        screen.queryByText("Failed to submit the coworker skill for review"),
      ).not.toBeInTheDocument();
    });

    it("closes the details drawer so the collision banner is visible", async () => {
      mockSkillId = "skill-draft";
      mockUseGet.mockReturnValue({
        data: createSkill("skill-draft", "Draft Skill", { status: "draft" }),
      });
      renderDraftRow();
      mockCheckCollisions.mockResolvedValue({
        ...noCollisions,
        utterance_collisions: [
          {
            matched_skill_id: "skill-active",
            matched_skill_name: "Active Skill",
            matched_utterance: "Reset my password",
            similarity: 0.92,
            utterance: "Reset my password",
          },
        ],
      });

      confirmMoveToStaging();

      await waitFor(() =>
        expect(mockReplace).toHaveBeenCalledWith("/coworker-skills", {
          scroll: false,
        }),
      );
    });

    it("closes the details drawer on a clone same-status refusal", () => {
      mockSkillId = "skill-draft";
      mockUseGet.mockReturnValue({
        data: createSkill("skill-draft", "Draft Skill", { status: "draft" }),
      });
      renderDraftRow();
      const { onError } = mockUseUpdate.mock.calls.at(-1)![0];
      act(() => {
        onError(
          new StudioApiError(409, "Conflict", new Response(), {
            detail: { code: "SKILL_CLONE_SAME_STATUS" },
          }),
          { skillId: "skill-draft", body: { status: "staging" } },
        );
      });

      expect(mockReplace).toHaveBeenCalledWith("/coworker-skills", {
        scroll: false,
      });
    });

    it("does not stage the skill when the check is cancelled", async () => {
      const update = renderDraftRow();
      let resolveCheck: (value: typeof noCollisions) => void = () => {};
      mockCheckCollisions.mockReturnValue(
        new Promise((resolve) => {
          resolveCheck = resolve;
        }),
      );

      confirmMoveToStaging();
      await waitFor(() => expect(mockCheckCollisions).toHaveBeenCalled());
      fireEvent.click(
        within(screen.getByRole("dialog")).getByRole("button", {
          name: "Cancel",
        }),
      );
      await act(async () => resolveCheck(noCollisions));

      expect(update).not.toHaveBeenCalled();
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("keeps the dialog open with an error when the check fails", async () => {
      const update = renderDraftRow();
      mockCheckCollisions.mockRejectedValue(new Error("network"));

      confirmMoveToStaging();

      expect(
        await within(screen.getByRole("dialog")).findByRole("alert"),
      ).toHaveTextContent("Failed to move the coworker skill to staging");
      expect(update).not.toHaveBeenCalled();
    });

    it("confirms the move with an auto-dismissing success banner", () => {
      jest.useFakeTimers();
      try {
        renderDraftRow();
        const { onSuccess } = mockUseUpdate.mock.calls.at(-1)![0];
        act(() => {
          onSuccess(
            createSkill("skill-draft", "Draft Skill", { status: "staging" }),
            { skillId: "skill-draft", body: { status: "staging" } },
          );
        });

        expect(
          screen.getByText("Draft Skill moved to staging."),
        ).toBeInTheDocument();

        act(() => {
          jest.advanceTimersByTime(5_000);
        });
        expect(
          screen.queryByText("Draft Skill moved to staging."),
        ).not.toBeInTheDocument();
      } finally {
        jest.useRealTimers();
      }
    });

    it("closes the dialog without updating on cancel", () => {
      const update = renderDraftRow();

      fireEvent.click(
        within(screen.getByTestId("row-skill-draft")).getByRole("button", {
          name: "Move to staging",
        }),
      );
      fireEvent.click(
        within(screen.getByRole("dialog")).getByRole("button", {
          name: "Cancel",
        }),
      );

      expect(update).not.toHaveBeenCalled();
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    const renderStagingRow = () => {
      allowEdit();
      const update = jest.fn().mockResolvedValue(undefined);
      mockUseUpdate.mockReturnValue({ update, isPending: false });
      mockUseList.mockReturnValue({
        data: [
          createSkill("skill-staging", "Staging Skill", { status: "staging" }),
        ],
        isLoading: false,
        refetch: jest.fn(),
      });
      mockGetSkill.mockResolvedValue(
        createSkill("skill-staging", "Staging Skill", {
          status: "staging",
          utterances: [
            { utterance_id: "u-1", utterance_text: "Reset my password" },
          ],
        }),
      );
      renderDashboard();
      return update;
    };

    const confirmSubmitForReview = () => {
      fireEvent.click(
        within(screen.getByTestId("row-skill-staging")).getByRole("button", {
          name: "Submit for review",
        }),
      );
      fireEvent.click(
        within(
          screen.getByRole("dialog", {
            name: "Submit the coworker skill for review?",
          }),
        ).getByRole("button", { name: "Check and submit for review" }),
      );
    };

    it("checks utterances before submitting a staging skill for review", async () => {
      const update = renderStagingRow();

      confirmSubmitForReview();

      await waitFor(() =>
        expect(update).toHaveBeenCalledWith({
          skillId: "skill-staging",
          body: { status: "pending" },
        }),
      );
      expect(mockCheckCollisions).toHaveBeenCalledWith(
        {
          skill_id: "skill-staging",
          statuses: ["active", "pending", "staging"],
          utterances: ["Reset my password"],
        },
        expect.any(AbortSignal),
      );
    });

    it("dims cancel while the submit-for-review check runs", async () => {
      renderStagingRow();
      mockCheckCollisions.mockReturnValue(new Promise(() => {}));

      confirmSubmitForReview();

      const dialog = screen.getByRole("dialog");
      expect(
        await within(dialog).findByText(
          "Checking for utterance collisions. This can take up to a minute, so keep this window open.",
        ),
      ).toBeInTheDocument();
      expect(
        within(dialog).getByRole("button", { name: "Checking…" }),
      ).toBeDisabled();
      expect(
        within(dialog).getByRole("button", { name: "Cancel" }),
      ).toBeDisabled();
    });

    it("blocks review and links to the utterance collision check on overlap", async () => {
      const update = renderStagingRow();
      mockCheckCollisions.mockResolvedValue({
        ...noCollisions,
        utterance_collisions: [
          {
            matched_skill_id: "skill-active",
            matched_skill_name: "Active Skill",
            matched_utterance: "Reset my password",
            similarity: 0.92,
            utterance: "Reset my password",
          },
        ],
      });

      confirmSubmitForReview();

      const alert = await screen.findByRole("alert");
      expect(alert).toHaveTextContent(
        "Can't submit for review: utterance collision found",
      );
      expect(alert).toHaveTextContent(
        "This skill shares utterances with an active, pending, or staging skill. Resolve the overlaps, then submit it again.",
      );
      expect(alert).toHaveTextContent(
        "To submit it for review, contact the Platform team. Slack channel: okta-one-studio",
      );
      expect(
        within(alert).getByRole("link", { name: "okta-one-studio" }),
      ).toHaveAttribute(
        "href",
        "https://okta.enterprise.slack.com/archives/C0C9PCGGLAV",
      );
      expect(update).not.toHaveBeenCalled();
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      // Staging skills are locked from editing, so there is no edit link.
      expect(
        within(alert).queryByRole("button", {
          name: "Run utterance collision",
        }),
      ).not.toBeInTheDocument();
    });

    it("confirms review submission with an auto-dismissing success banner", () => {
      jest.useFakeTimers();
      try {
        renderStagingRow();
        const { onSuccess } = mockUseUpdate.mock.calls.at(-1)![0];
        act(() => {
          onSuccess(
            createSkill("skill-staging", "Staging Skill", {
              status: "pending",
            }),
            { skillId: "skill-staging", body: { status: "pending" } },
          );
        });

        expect(
          screen.getByText("Staging Skill submitted for review."),
        ).toBeInTheDocument();

        act(() => {
          jest.advanceTimersByTime(5_000);
        });
        expect(
          screen.queryByText("Staging Skill submitted for review."),
        ).not.toBeInTheDocument();
      } finally {
        jest.useRealTimers();
      }
    });

    it("shows a submit-for-review error without the staging error", () => {
      allowEdit();
      mockUseUpdate.mockReturnValue({ update: jest.fn(), isPending: false });
      mockUseList.mockReturnValue({
        data: [
          createSkill("skill-staging", "Staging Skill", { status: "staging" }),
        ],
        isLoading: false,
        refetch: jest.fn(),
      });
      renderDashboard();

      const { onError } = mockUseUpdate.mock.calls.at(-1)![0];
      act(() => {
        onError(new Error("conflict"), { body: { status: "pending" } });
      });

      expect(screen.getByRole("alert")).toHaveTextContent(
        "Failed to submit the coworker skill for review",
      );
    });

    it.each([
      [
        "staging",
        "Can't move to staging: Parent Skill is already in staging",
        "A skill and its clone can't be in the same state. Move the parent or clone out of staging, then try again.",
      ],
      [
        "pending",
        "Can't submit for review: Parent Skill is already pending",
        "A skill and its clone can't be in the same state. Wait for the parent or clone to leave review, then submit it again.",
      ],
    ])(
      "explains a %s refusal when the parent or clone is already there",
      (status, title, text) => {
        renderStagingRow();
        const { onError } = mockUseUpdate.mock.calls.at(-1)![0];
        act(() => {
          onError(
            new StudioApiError(409, "Conflict", new Response(), {
              detail: {
                code: "SKILL_CLONE_SAME_STATUS",
                conflicting_skill_name: "Parent Skill",
              },
            }),
            { skillId: "skill-staging", body: { status } },
          );
        });

        const alert = screen.getByRole("alert");
        expect(alert).toHaveTextContent(title);
        expect(alert).toHaveTextContent(text);
        expect(alert).not.toHaveTextContent("Failed to");
      },
    );

    it("falls back to a generic title when the conflicting skill is unnamed", () => {
      renderStagingRow();
      const { onError } = mockUseUpdate.mock.calls.at(-1)![0];
      act(() => {
        onError(
          new StudioApiError(409, "Conflict", new Response(), {
            detail: { code: "SKILL_CLONE_SAME_STATUS" },
          }),
          { skillId: "skill-staging", body: { status: "pending" } },
        );
      });

      expect(screen.getByRole("alert")).toHaveTextContent(
        "Can't submit for review: a related skill is already pending",
      );
    });

    it("shows a move-to-draft error without the other promotion errors", () => {
      allowEdit();
      mockUseUpdate.mockReturnValue({ update: jest.fn(), isPending: false });
      mockUseList.mockReturnValue({
        data: [
          createSkill("skill-staging", "Staging Skill", { status: "staging" }),
        ],
        isLoading: false,
        refetch: jest.fn(),
      });
      renderDashboard();

      const { onError } = mockUseUpdate.mock.calls.at(-1)![0];
      act(() => {
        onError(new Error("conflict"), { body: { status: "draft" } });
      });

      expect(screen.getByRole("alert")).toHaveTextContent(
        "Failed to move the coworker skill back to draft",
      );
    });
  });

  it.each([
    ["active", true],
    ["staging", true],
    ["draft", false],
    ["pending", true],
    ["failed", true],
    ["deactivated", false],
    ["unknown", false],
    [undefined, false],
    [null, false],
    ["", false],
    ["   ", false],
    [" ACTIVE ", true],
    [" STAGING ", true],
  ])("gates the list Clone action for %s", (status, enabled) => {
    mockUseList.mockReturnValue({
      data: [
        createSkill("clone-source", "Clone source", {
          status: status as string,
        }),
      ],
    });
    renderDashboard();
    const row = within(screen.getByTestId("row-clone-source"));
    if (enabled) {
      const cloneButton = row.getByRole("button", {
        name: "Clone",
      });
      expect(cloneButton).toBeEnabled();
      fireEvent.click(cloneButton);
      expect(
        screen.getByRole("dialog", { name: "Clone the coworker skill" }),
      ).toBeVisible();
    } else {
      expect(
        row.queryByRole("button", { name: "Clone" }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("dialog", { name: "Clone the coworker skill" }),
      ).not.toBeInTheDocument();
    }
  });

  it.each([true, false])(
    "checks active agent clone access for admin=%s without ownership",
    (isSuperAdmin) => {
      mockUseCapabilityContext.mockReturnValue({
        hasStudioRole: true,
        access: null,
        isLoading: false,
        error: null,
        refresh: jest.fn().mockResolvedValue(undefined),
        isSuperAdmin,
        owns: () => false,
        hasOwnership: () => false,
        canUsePolicy: jest.fn(() => true),
      });
      mockUseList.mockReturnValue({
        data: [
          createSkill("active-agent", "Active agent", { status: "active" }),
        ],
      });
      renderDashboard();
      const button = within(screen.getByTestId("row-active-agent")).getByRole(
        "button",
        { name: "Clone" },
      );
      if (isSuperAdmin) {
        expect(button).toBeEnabled();
        fireEvent.click(button);
        expect(
          screen.getByRole("dialog", { name: "Clone the coworker skill" }),
        ).toBeVisible();
      } else {
        expect(button).toBeDisabled();
      }
    },
  );

  it("closes clone confirmation before permission refresh and navigation finish", async () => {
    let finishRefresh!: () => void;
    mockSkillId = detailId;
    mockUseGet.mockReturnValue({
      data: createSkill(detailId, "Active agent", { status: "active" }),
    });
    renderDashboard();
    mockUseCapabilityContext.mockReturnValue({
      ...mockUseCapabilityContext(),
      refresh: () =>
        new Promise<void>((resolve) => {
          finishRefresh = resolve;
        }),
    });
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Clone coworker skill",
      }),
    );
    let completion!: Promise<void>;
    act(() => {
      completion = mockUseClone.mock.calls
        .at(-1)?.[0]
        .onSuccess(createSkill("new-clone", "Cloned agent"));
    });
    expect(
      screen.queryByRole("dialog", { name: "Clone the coworker skill" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(mockPush).not.toHaveBeenCalled();
    await act(async () => {
      finishRefresh();
      await completion;
    });
    expect(mockPush).toHaveBeenLastCalledWith(
      "/coworker-skills/new-clone/edit?step=profile",
    );
  });

  it("retries permission refresh without creating another clone", async () => {
    const clone = jest.fn();
    let finishRefresh!: () => void;
    const recovery = new Promise<void>((resolve) => {
      finishRefresh = resolve;
    });
    const refresh = jest
      .fn()
      .mockRejectedValueOnce(new Error("Unavailable"))
      .mockReturnValue(recovery);
    mockUseCapabilityContext.mockReturnValue({
      ...mockUseCapabilityContext(),
      refresh,
    });
    mockUseClone.mockReturnValue({ clone, isPending: false });
    renderDashboard();
    await act(async () => {
      await mockUseClone.mock.calls
        .at(-1)?.[0]
        .onSuccess(createSkill("new-clone", "Cloned agent"));
    });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Your cloned draft was created",
    );
    expect(mockPush).not.toHaveBeenCalled();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    });
    const cloneButton = within(screen.getAllByRole("article")[0]).getByRole(
      "button",
      { name: "Clone" },
    );
    expect(cloneButton).toBeDisabled();
    fireEvent.click(cloneButton);
    expect(
      screen.queryByRole("dialog", { name: "Clone the coworker skill" }),
    ).not.toBeInTheDocument();
    expect(mockPush).not.toHaveBeenCalled();
    await act(async () => {
      finishRefresh();
      await recovery;
    });
    expect(refresh).toHaveBeenCalledTimes(2);
    expect(refresh).toHaveBeenLastCalledWith({ throwOnError: true });
    expect(clone).not.toHaveBeenCalled();
    expect(mockPush).toHaveBeenLastCalledWith(
      "/coworker-skills/new-clone/edit?step=profile",
    );
  });

  it("ignores clone completion after unmount", async () => {
    const { unmount } = renderDashboard();
    const onSuccess = mockUseClone.mock.calls.at(-1)?.[0].onSuccess;
    unmount();
    await act(async () => {
      await onSuccess(createSkill("new-clone", "Cloned agent"));
    });
    expect(mockPush).not.toHaveBeenCalled();
  });

  it("cancels clone confirmation without creating an agent", () => {
    const clone = jest.fn();
    mockUseClone.mockReturnValue({ clone, isPending: false });
    renderDashboard();
    fireEvent.click(
      within(screen.getAllByRole("article")[0]).getByRole("button", {
        name: "Clone",
      }),
    );
    const dialog = screen.getByRole("dialog", {
      name: "Clone the coworker skill",
    });
    expect(dialog).toHaveTextContent(
      "A clone of the coworker skill will be created.",
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(
      screen.queryByRole("dialog", { name: "Clone the coworker skill" }),
    ).not.toBeInTheDocument();
    expect(clone).not.toHaveBeenCalled();
  });

  it("opens the prefilled draft wizard after cloning", async () => {
    mockSearchParams = new URLSearchParams(
      "status=active&owner=mine&tracking=demo",
    );
    renderDashboard();
    const created = createSkill("new-clone", "Cloned agent", {
      status: "draft",
    });
    await act(async () => {
      await mockUseClone.mock.calls.at(-1)?.[0].onSuccess(created);
    });
    expect(mockPush).toHaveBeenLastCalledWith(
      "/coworker-skills/new-clone/edit?step=profile",
    );
  });

  it("shows a clone error banner without navigating or adding a row", async () => {
    renderDashboard();
    fireEvent.click(
      within(screen.getAllByRole("article")[0]).getByRole("button", {
        name: "Clone",
      }),
    );
    const originalRows = screen.getAllByRole("article").length;
    await act(async () => {
      mockUseClone.mock.calls.at(-1)?.[0].onError(new Error("Server failure"));
    });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Failed to clone coworker skill",
    );
    expect(screen.getAllByRole("article")).toHaveLength(originalRows);
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("shows accessible progress while cloning", () => {
    const { rerender } = renderDashboard();
    fireEvent.click(
      within(screen.getAllByRole("article")[0]).getByRole("button", {
        name: "Clone",
      }),
    );
    mockUseClone.mockReturnValue({ clone: jest.fn(), isPending: true });
    rerender(<SkillsDashboard />);
    const dialog = within(
      screen.getByRole("dialog", { name: "Clone the coworker skill" }),
    );
    expect(dialog.getByRole("button", { name: /Cloning/ })).toBeDisabled();
    expect(dialog.getByRole("button", { name: /Cloning/ })).toHaveTextContent(
      "",
    );
    expect(dialog.getByRole("status")).toHaveTextContent(/Cloning/);
  });

  it.each(["draft", "active", "pending", "archived"])(
    "shows draft next steps only for draft, status=%s",
    (status) => {
      mockSkillId = detailId;
      mockUseGet.mockReturnValue({
        data: createSkill(detailId, "Agent", { status }),
      });
      renderDashboard();
      const panel = within(screen.getByRole("dialog"));
      const collisionLink = panel.queryByRole("link", {
        name: "Test and fix all high-similarity collisions",
      });
      const evalLink = panel.queryByRole("link", {
        name: "Evaluate the coworker skill",
      });
      if (status === "draft") {
        expect(collisionLink).toHaveAttribute(
          "href",
          `/coworker-skills/${detailId}/edit?step=set-utterances`,
        );
        expect(evalLink).toHaveAttribute("href", "/datasets");
      } else {
        expect(collisionLink).not.toBeInTheDocument();
        expect(evalLink).not.toBeInTheDocument();
      }
    },
  );

  it("links a clone's subtitle to its parent's view page", () => {
    mockSkillId = detailId;
    mockUseGet.mockReturnValue({
      data: createSkill(detailId, "Cloned agent", {
        source_skill_id: "parent-id",
        source_skill_name: "Parent agent",
      }),
    });
    renderDashboard();
    const panel = within(screen.getByRole("dialog"));
    expect(panel.getByText(/The coworker skill is cloned from/)).toBeVisible();
    const parentLink = panel.getByRole("link", { name: /Parent agent/ });
    expect(parentLink).toHaveAttribute("target", "_blank");
    expect(parentLink).toHaveAttribute("rel", "noopener noreferrer");
    expect(parentLink).toHaveAttribute("href", "/coworker-skills/parent-id");
  });

  it("opens the ownership step from Add co-owners in the drawer", () => {
    mockSkillId = detailId;
    mockUseGet.mockReturnValue({
      data: createSkill(detailId, "Draft agent", { status: "draft" }),
    });
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "owner@example.com",
        ownership: { skill: [detailId] },
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn().mockResolvedValue(undefined),
      isSuperAdmin: false,
      owns: () => true,
      hasOwnership: () => true,
      canUsePolicy: jest.fn(() => true),
    });
    renderDashboard();
    const panel = within(screen.getByRole("dialog"));
    fireEvent.click(panel.getByRole("button", { name: "More" }));
    fireEvent.click(panel.getByRole("button", { name: "Add co-owners" }));
    expect(mockPush).toHaveBeenLastCalledWith(
      `/coworker-skills/${detailId}/edit?step=ownership`,
    );
  });

  it.each([undefined, null, "", "   ", "unknown", "archived"])(
    "hides drawer cloning for non-cloneable status %s",
    (status) => {
      mockSkillId = detailId;
      mockUseGet.mockReturnValue({
        data: createSkill(detailId, "Agent", { status }),
      });
      renderDashboard();
      const panel = within(screen.getByRole("dialog"));
      fireEvent.click(panel.getByRole("button", { name: "More" }));
      expect(
        panel.queryByRole("button", { name: "Clone" }),
      ).not.toBeInTheDocument();
    },
  );

  it("clones an active agent directly from the primary drawer action", () => {
    const clone = jest.fn().mockResolvedValue({});
    mockUseClone.mockReturnValue({ clone, isPending: false });
    mockSkillId = detailId;
    mockUseGet.mockReturnValue({
      data: createSkill(detailId, "Active agent", { status: "active" }),
    });
    renderDashboard();
    const panel = within(screen.getByRole("dialog"));
    fireEvent.click(
      panel.getByRole("button", { name: "Clone coworker skill" }),
    );
    expect(clone).not.toHaveBeenCalled();
    fireEvent.click(
      within(
        screen.getByRole("dialog", { name: "Clone the coworker skill" }),
      ).getByRole("button", { name: "Clone" }),
    );
    expect(clone).toHaveBeenCalledWith({ skillId: detailId });
  });

  it("disables cloning while a clone request is pending", () => {
    mockUseClone.mockReturnValue({ clone: jest.fn(), isPending: true });
    mockSkillId = detailId;
    renderDashboard();
    const panel = within(screen.getByRole("dialog"));
    fireEvent.click(panel.getByRole("button", { name: "More" }));
    expect(panel.getByRole("button", { name: "Cloning…" })).toBeDisabled();
  });

  it("disables More while cached details are being refetched", () => {
    mockSkillId = detailId;
    mockUseGet.mockReturnValue({ data: skills[0], isFetching: true });
    renderDashboard();
    expect(
      within(screen.getByRole("dialog")).getByRole("button", { name: "More" }),
    ).toBeDisabled();
  });

  it.each(["not-a-uuid", "404", "403"])(
    "shows an unavailable message for %s",
    (failure) => {
      mockSkillId = failure === "not-a-uuid" ? failure : detailId;
      mockUseGet.mockReturnValue({
        isError: failure !== "not-a-uuid",
        error: new StudioApiError(Number(failure), "Missing", new Response()),
      });
      renderDashboard();
      expect(screen.getByRole("alert")).toHaveTextContent(
        "This coworker skill does not exist or you do not have access to it.",
      );
      expect(
        within(screen.getByRole("dialog")).getByRole("button", {
          name: "Submit for review",
        }),
      ).toBeDisabled();
      expect(
        within(screen.getByRole("dialog")).getByRole("button", {
          name: "More",
        }),
      ).toBeDisabled();
      expect(
        screen.queryByRole("button", { name: "Retry" }),
      ).not.toBeInTheDocument();
      if (failure === "not-a-uuid") {
        expect(mockUseGet).toHaveBeenLastCalledWith(
          { skillId: "" },
          expect.objectContaining({ enabled: false }),
        );
      }
    },
  );

  it("allows retry after a transient detail error", () => {
    mockSkillId = detailId;
    const refetch = jest.fn();
    mockUseGet.mockReturnValue({
      isError: true,
      error: new StudioApiError(500, "Failed", new Response()),
      refetch,
    });
    renderDashboard();
    expect(screen.getByRole("alert")).toHaveTextContent("Please try again");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("enables detail edit for a non-owner when the policy has no per-skill filter", () => {
    mockSkillId = detailId;
    mockUseGet.mockReturnValue({
      data: createSkill(detailId, "Editable agent"),
    });
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "sme@example.com",
        ownership: {},
        policies: {
          "skill:edit": {
            allowed: true,
            filterByOwner: false,
            skillNames: [],
          },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: () => false,
      hasOwnership: () => false,
      canUsePolicy: jest.fn(() => true),
    });
    renderDashboard();
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "More",
      }),
    );
    const edit = within(screen.getByRole("dialog")).getByRole("button", {
      name: "Edit",
    });
    expect(edit).toBeEnabled();
    fireEvent.click(edit);
    expect(mockPush).toHaveBeenCalledWith(`/coworker-skills/${detailId}/edit`);
  });

  it.each([true, false])(
    "preserves detail edit ownership checks when the policy filters by owner: %s",
    (owns) => {
      mockSkillId = detailId;
      mockUseGet.mockReturnValue({
        data: createSkill(detailId, "Editable agent"),
      });
      mockUseCapabilityContext.mockReturnValue({
        hasStudioRole: true,
        access: {
          isSuperAdmin: false,
          email: "owner@example.com",
          ownership: owns ? { skill: [detailId] } : {},
          policies: {
            "skill:edit": {
              allowed: true,
              filterByOwner: true,
              skillNames: [],
            },
          },
        },
        isLoading: false,
        error: null,
        refresh: jest.fn(),
        isSuperAdmin: false,
        owns: () => owns,
        hasOwnership: () => owns,
        canUsePolicy: jest.fn(() => true),
      });
      renderDashboard();
      fireEvent.click(
        within(screen.getByRole("dialog")).getByRole("button", {
          name: "More",
        }),
      );
      const edit = within(screen.getByRole("dialog")).getByRole("button", {
        name: "Edit",
      });
      if (owns) {
        expect(edit).toBeEnabled();
        fireEvent.click(edit);
        expect(mockPush).toHaveBeenCalledWith(
          `/coworker-skills/${detailId}/edit`,
        );
      } else expect(edit).toBeDisabled();
    },
  );

  it("configures sentence-case sort labels without changing visible headings", () => {
    renderDashboard();
    const { columns } = mockListingPageTemplate.mock.calls.at(-1)![0];
    expect(
      columns.map(
        ({ header, sortLabel }: { header: string; sortLabel?: string }) => [
          header,
          sortLabel,
        ],
      ),
    ).toEqual([
      ["Coworker skill name", "coworker skill name"],
      ["Status", "status"],
      ["Description", "description"],
      ["Coworker", "coworker"],
      ["Owner", "owner"],
      ["Last edit time", "last edit time"],
      ["", undefined],
    ]);
  });

  it("uses the Studio apiClient list hook through ListingPageTemplate", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: (_entityType, entityId) => entityId === "skill-1",
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    renderDashboard();

    expect(mockUseList).toHaveBeenCalled();
    expect(mockListingPageTemplate).toHaveBeenCalledWith(
      expect.objectContaining({
        emptyState: expect.objectContaining({
          description: "No coworker skills to display",
          primaryAction: expect.objectContaining({
            label: "Create coworker skill",
          }),
          title: "No coworker skills",
        }),
        source: expect.objectContaining({ type: "query" }),
        title: expect.any(Function),
      }),
      undefined,
    );
    expect(
      screen.getByRole("heading", { name: "Coworker Skills (2)" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Owned Skill")).toBeInTheDocument();
    expect(screen.getByText("Unowned Skill")).toBeInTheDocument();
  });

  it("opens reviewer management on its dedicated page", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: jest.fn(),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    renderDashboard();

    const { secondaryActions } = mockListingPageTemplate.mock.calls.at(-1)![0];
    const manageReviewers = secondaryActions.find(
      ({ label }: { label: string }) => label === "Manage reviewers",
    );
    manageReviewers.onClick();

    expect(mockPush).toHaveBeenCalledWith("/coworker-skills/reviewers");
  });

  it("shows the post-create callout, links the agent name, and clears create query params", () => {
    mockSearchParams = new URLSearchParams({
      "agent-name": "Draft Agent",
      id: "created-skill-id",
    });
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    renderDashboard();

    expect(
      screen.getByTestId("expert-agent-saved-draft-notice"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: '"Draft Agent"' })).toHaveAttribute(
      "href",
      "/coworker-skills/created-skill-id/edit",
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      'A coworker skill, "Draft Agent", has been successfully saved as a draft.',
    );
    expect(mockReplace).toHaveBeenCalledWith("/coworker-skills");
  });

  it("renders the empty Coworker Skills state with create navigation", async () => {
    const user = userEvent.setup();
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });
    mockUseList.mockReturnValue({
      data: [],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    expect(
      screen.getByRole("heading", { name: "No coworker skills" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("No coworker skills to display"),
    ).toBeInTheDocument();

    await user.click(
      screen.getAllByRole("button", { name: "Create coworker skill" }).at(-1)!,
    );

    expect(mockPush).toHaveBeenCalledWith("/coworker-skills/create");
  });

  it("uses generated SkillResponse rows and preserves RBAC edit state", async () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "owner@example.com",
        ownership: { skill: ["skill-1"] },
        policies: {
          "skill:edit": { allowed: true, filterByOwner: true, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: (_entityType, entityId) => entityId === "skill-1",
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    mockUseList.mockReturnValue({
      data: [
        createSkill("skill-1", "Owned Skill", {
          owners: [
            {
              display_name: "Creator",
              email: "creator@example.com",
              status: "active",
              user_id: "user-1",
            },
          ],
        }),
        createSkill("skill-2", "Unowned Skill", {
          owners: [
            {
              display_name: "Finance Owner",
              email: "finance@example.com",
              status: "active",
              user_id: "user-2",
            },
            {
              display_name: "Backup Owner",
              email: "backup@example.com",
              status: "active",
              user_id: "user-3",
            },
          ],
        }),
      ],
      isLoading: false,
      refetch: jest.fn(),
    });

    const user = userEvent.setup();

    renderDashboard();

    expect(screen.getByRole("link", { name: "Owned Skill" })).toHaveAttribute(
      "href",
      "/coworker-skills/skill-1",
    );
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    const descriptionCell = screen.getByText("Owned Skill description");
    await user.hover(descriptionCell);
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Owned Skill description",
    );
    await user.unhover(descriptionCell);

    const singleOwnerCell = screen.getByText("Creator");
    expect(singleOwnerCell).toBeInTheDocument();
    await user.hover(singleOwnerCell);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    const multiOwnerCell = screen.getByText("+1").parentElement as HTMLElement;
    expect(multiOwnerCell).toHaveTextContent("Finance Owner +1");
    expect(multiOwnerCell).toBeInTheDocument();
    await user.hover(multiOwnerCell);
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Finance Owner, Backup Owner",
    );
    await user.unhover(multiOwnerCell);
    expect(
      screen.getAllByRole("button", { name: "Edit" })[0],
    ).not.toBeDisabled();
    expect(screen.getAllByRole("button", { name: "Edit" })[1]).toBeDisabled();
  });

  it("gates super admin edit permission on status alone once the policy is allowed", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: true,
        email: "admin@example.com",
        ownership: {},
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => false),
      canUsePolicy: jest.fn(() => true),
    });
    mockUseList.mockReturnValue({
      data: [
        createSkill("skill-draft", "Draft Skill", { status: "draft" }),
        createSkill("skill-active", "Active Skill", { status: "active" }),
        createSkill("skill-staging", "Staging Skill", { status: "staging" }),
        createSkill("skill-failed", "Failed Skill", { status: "failed" }),
      ],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    expect(
      within(screen.getByTestId("row-skill-draft")).getByRole("button", {
        name: "Edit",
      }),
    ).not.toBeDisabled();
    expect(
      within(screen.getByTestId("row-skill-active")).getByRole("button", {
        name: "Edit",
      }),
    ).toBeDisabled();
    expect(
      within(screen.getByTestId("row-skill-staging")).getByRole("button", {
        name: "Edit",
      }),
    ).toBeDisabled();
    expect(
      within(screen.getByTestId("row-skill-failed")).getByRole("button", {
        name: "Edit",
      }),
    ).toBeDisabled();
  });

  it("enables canEditSkill for a non-owner SME scoped to the skill by name (BTGAI-3248)", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "sme@example.com",
        ownership: {},
        policies: {
          "skill:edit": {
            allowed: true,
            filterByOwner: true,
            skillNames: ["SME Skill"],
          },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => false),
      canUsePolicy: jest.fn(() => true),
    });
    mockUseList.mockReturnValue({
      data: [createSkill("skill-sme", "SME Skill", { status: "draft" })],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    expect(
      within(screen.getByTestId("row-skill-sme")).getByRole("button", {
        name: "Edit",
      }),
    ).not.toBeDisabled();
  });

  it("disables canEditSkill for a non-owner SME not scoped to this skill's name", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "sme@example.com",
        ownership: {},
        policies: {
          "skill:edit": {
            allowed: true,
            filterByOwner: true,
            skillNames: ["Some Other Skill"],
          },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => false),
      canUsePolicy: jest.fn(() => true),
    });
    mockUseList.mockReturnValue({
      data: [createSkill("skill-sme", "SME Skill", { status: "staging" })],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    expect(
      within(screen.getByTestId("row-skill-sme")).getByRole("button", {
        name: "Edit",
      }),
    ).toBeDisabled();
  });

  it("enables canCloneSkill for a non-owner SME scoped to the skill by name (BTGAI-3248)", () => {
    // The clone API is guarded by the same target-scoped skill:edit policy as edit —
    // a scoped SME who can edit this row must also be able to clone it, or the UI
    // hides an action the server would actually permit.
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "sme@example.com",
        ownership: {},
        policies: {
          "skill:edit": {
            allowed: true,
            filterByOwner: true,
            skillNames: ["SME Skill"],
          },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => false),
      canUsePolicy: jest.fn(() => true),
    });
    mockUseList.mockReturnValue({
      data: [createSkill("skill-sme", "SME Skill", { status: "staging" })],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    expect(
      within(screen.getByTestId("row-skill-sme")).getByRole("button", {
        name: "Clone",
      }),
    ).not.toBeDisabled();
  });

  it("disables canCloneSkill for a non-owner SME not scoped to this skill's name", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "sme@example.com",
        ownership: {},
        policies: {
          "skill:edit": {
            allowed: true,
            filterByOwner: true,
            skillNames: ["Some Other Skill"],
          },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => false),
      canUsePolicy: jest.fn(() => true),
    });
    mockUseList.mockReturnValue({
      data: [createSkill("skill-sme", "SME Skill", { status: "staging" })],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    expect(
      within(screen.getByTestId("row-skill-sme")).getByRole("button", {
        name: "Clone",
      }),
    ).toBeDisabled();
  });

  it("routes enabled coworker skill menu actions and disables pending workflow actions", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "owner@example.com",
        ownership: {
          skill: [
            "skill-active",
            "skill-draft",
            "skill-pending",
            "skill-staging",
          ],
        },
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => true),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });
    mockUseList.mockReturnValue({
      data: [
        createSkill("skill-active", "Active Skill", { status: "active" }),
        createSkill("skill-draft", "Draft Skill", { status: "draft" }),
        createSkill("skill-pending", "Pending Skill", { status: "pending" }),
        createSkill("skill-staging", "Staging Skill", { status: "staging" }),
      ],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    const activeRow = screen.getByTestId("row-skill-active");
    const draftRow = screen.getByTestId("row-skill-draft");

    expect(
      within(activeRow).getByRole("button", { name: "Edit" }),
    ).toBeDisabled();

    fireEvent.click(within(draftRow).getByRole("button", { name: "Edit" }));
    expect(mockPush).toHaveBeenLastCalledWith(
      "/coworker-skills/skill-draft/edit",
    );
    expect(mockPrefetch).toHaveBeenCalledWith(
      "/coworker-skills/skill-draft/edit",
    );

    fireEvent.click(
      within(activeRow).getByRole("button", { name: "Eval testing" }),
    );
    expect(mockPush).toHaveBeenLastCalledWith("/datasets");

    fireEvent.click(
      within(activeRow).getByRole("button", {
        name: "Chat",
      }),
    );
    expect(mockPush).toHaveBeenLastCalledWith(
      `/play?skillId=${encodeURIComponent("skill-active")}`,
    );

    fireEvent.click(
      within(draftRow).getByRole("button", { name: "Add co-owners" }),
    );
    expect(mockPush).toHaveBeenLastCalledWith(
      "/coworker-skills/skill-draft/edit?step=ownership",
    );

    expect(
      within(activeRow).getByRole("button", {
        name: "Deactivate",
      }),
    ).toBeEnabled();
    expect(
      within(screen.getByTestId("row-skill-draft")).getByRole("button", {
        name: "Move to staging",
      }),
    ).toBeEnabled();
    expect(
      within(screen.getByTestId("row-skill-staging")).getByRole("button", {
        name: "Submit for review",
      }),
    ).toBeEnabled();
    expect(
      within(screen.getByTestId("row-skill-pending")).getByRole("button", {
        name: "Withdraw from review",
      }),
    ).toBeEnabled();
  });

  it("disables Deactivate for an editor who does not own the skill", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "editor@example.com",
        ownership: {},
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });
    mockUseList.mockReturnValue({
      data: [createSkill("skill-active", "Active Skill", { status: "active" })],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    expect(
      within(screen.getByTestId("row-skill-active")).getByRole("button", {
        name: "Deactivate",
      }),
    ).toBeDisabled();
  });

  it("lets an owner withdraw a pending skill through the owner-scoped update", async () => {
    const update = jest.fn().mockResolvedValue(undefined);
    mockUseUpdate.mockReturnValue({ update, isPending: false });
    mockUseList.mockReturnValue({
      data: [
        createSkill("skill-pending", "Pending Skill", { status: "pending" }),
      ],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    fireEvent.click(
      within(screen.getByTestId("row-skill-pending")).getByRole("button", {
        name: "Withdraw from review",
      }),
    );
    fireEvent.click(
      within(
        screen.getByRole("dialog", { name: "Withdraw from review?" }),
      ).getByRole("button", { name: "Withdraw" }),
    );

    await waitFor(() =>
      expect(update).toHaveBeenCalledWith({
        skillId: "skill-pending",
        body: { status: "draft" },
      }),
    );
  });

  it("opens the coworker skill details drawer from the name link", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: {
        isSuperAdmin: false,
        email: "owner@example.com",
        ownership: { skill: ["skill-1"] },
        policies: {
          "skill:edit": { allowed: true, filterByOwner: false, skillNames: [] },
        },
      },
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: false,
      owns: (_entityType, entityId) => entityId === "skill-1",
      hasOwnership: jest.fn(),
      canUsePolicy: jest.fn(() => true),
    });

    const { rerender } = renderDashboard();

    fireEvent.click(screen.getByRole("link", { name: "Owned Skill" }));
    expect(mockPush).toHaveBeenCalledWith("/coworker-skills/skill-1", {
      scroll: false,
    });
    mockSkillId = detailId;
    rerender(<SkillsDashboard />);

    const drawer = screen.getByRole("dialog", {
      name: "Coworker skill details",
    });

    expect(drawer).toBeInTheDocument();
    expect(mockResourceDetailsDrawer).toHaveBeenLastCalledWith(
      expect.objectContaining({
        size: "lg",
        width: "64rem",
      }),
      undefined,
    );
    expect(
      within(drawer).getByRole("heading", { name: "Owned Skill" }),
    ).toBeInTheDocument();
    expect(
      within(drawer).getByText("Owned Skill description"),
    ).toBeInTheDocument();
    expect(within(drawer).getByText("Status")).toBeInTheDocument();
    expect(within(drawer).getByText("Coworker")).toBeInTheDocument();
    // PII policy was removed from Studio (BTGAI-3145) — the setting was not
    // enforced end-to-end, so the drawer must not advertise one.
    expect(within(drawer).queryByText("PII policy")).not.toBeInTheDocument();
    expect(within(drawer).getByText("RAG collection")).toBeInTheDocument();
    expect(within(drawer).getByText("Owner")).toBeInTheDocument();
    expect(within(drawer).getByText("Creator")).toBeInTheDocument();
    expect(within(drawer).getByText("Last edit")).toBeInTheDocument();
    expect(
      within(drawer).getByText("01/01/2026, 12:00 AM by editor@example.com"),
    ).toBeInTheDocument();
    // Eval reports are hidden until an eval is linked to one skill (BTGAI-4186).
    expect(within(drawer).queryByText("Eval reports")).not.toBeInTheDocument();
    expect(
      within(drawer).queryByText("Evaluation results unavailable"),
    ).not.toBeInTheDocument();
    expect(within(drawer).getByText("Tools")).toBeInTheDocument();
    expect(
      within(drawer).getByText("Slack, Jira, ServiceNow"),
    ).toBeInTheDocument();
    expect(within(drawer).getAllByText("N/A").length).toBeGreaterThan(0);
    expect(within(drawer).queryByText("Created")).not.toBeInTheDocument();
    expect(within(drawer).queryByText("Created by")).not.toBeInTheDocument();
    const systemInstructionSection = within(drawer).getByRole("button", {
      name: /System Instruction/,
    });

    expect(systemInstructionSection).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(systemInstructionSection);
    expect(systemInstructionSection).toHaveAttribute("aria-expanded", "true");
    expect(within(drawer).getByText("System Instruction")).toBeInTheDocument();
    expect(
      within(drawer).getByText("Use support policy context before answering."),
    ).toBeInTheDocument();
    expect(mockUsePrompt).toHaveBeenCalledWith({ skillId: "skill-1" });

    const sampleUtterancesSection = within(drawer).getByRole("button", {
      name: "Utterances (1)",
    });
    expect(sampleUtterancesSection).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(sampleUtterancesSection);
    expect(sampleUtterancesSection).toHaveAttribute("aria-expanded", "true");
    expect(
      within(drawer).getByText(/How do I reset my password\?/),
    ).toBeInTheDocument();

    expect(
      within(drawer).queryByRole("button", { name: "Blocked Topics (2)" }),
    ).not.toBeInTheDocument();

    expect(
      within(drawer).queryByRole("button", { name: /Escalation Rule/ }),
    ).not.toBeInTheDocument();
    expect(
      within(drawer).getByRole("button", { name: "Clone coworker skill" }),
    ).toBeEnabled();
    expect(
      within(drawer).getByRole("button", { name: "Cancel" }),
    ).toBeInTheDocument();

    fireEvent.click(within(drawer).getByRole("button", { name: "Cancel" }));
    mockSkillId = undefined;
    rerender(<SkillsDashboard />);

    expect(
      screen.queryByRole("dialog", { name: "Coworker skill details" }),
    ).not.toBeInTheDocument();
  });

  it("matches draft and staging status filters when both are selected", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: jest.fn(() => false),
      hasOwnership: jest.fn(() => true),
      canUsePolicy: jest.fn(() => true),
    });
    mockUseList.mockReturnValue({
      data: [
        createSkill("skill-draft", "Draft Skill", { status: "draft" }),
        createSkill("skill-active", "Active Skill", { status: "active" }),
        createSkill("skill-staging", "Staging Skill", { status: "staging" }),
        createSkill("skill-pending", "Pending Skill", { status: "pending" }),
        createSkill("skill-failed", "Failed Skill", { status: "failed" }),
      ],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    const props = mockListingPageTemplate.mock.calls[0][0];
    const rows = props.source.selectRows(
      mockUseList.mock.results[0].value.data,
    );
    const statusFilter = props
      .filters(rows)
      .find((filter: any) => filter.id === "status");
    const selectedStatuses = ["draft", "staging"];

    expect(
      rows
        .filter((row: SkillResponse) =>
          statusFilter.matcher(row, selectedStatuses),
        )
        .map((row: SkillResponse) => row.status),
    ).toEqual(["draft", "staging"]);
    expect(statusFilter.matcher(rows[1], selectedStatuses)).toBe(false);
    expect(statusFilter.matcher(rows[3], selectedStatuses)).toBe(false);
    expect(statusFilter.matcher(rows[4], selectedStatuses)).toBe(false);
  });

  it("applies an exact lifecycle filter opened from the dashboard", () => {
    mockSearchParams = new URLSearchParams({
      dashboardStatus: "staging",
      owner: "mine",
    });
    mockUseList.mockReturnValue({
      data: [
        createSkill("skill-active", "Active Skill", { status: "active" }),
        createSkill("skill-staging", "Staging Skill", {
          status: "staging",
        }),
      ],
      isLoading: false,
      refetch: jest.fn(),
    });

    renderDashboard();

    const props = mockListingPageTemplate.mock.calls[0][0];
    const rows = props.source.selectRows(
      mockUseList.mock.results[0].value.data,
    );
    const statusFilter = props
      .filters(rows)
      .find((filter: any) => filter.id === "dashboardStatus");

    expect(statusFilter.label).toBe("Status");
    expect(statusFilter.options).toEqual([
      { label: "Staging", value: "staging" },
    ]);
    expect(statusFilter.matcher(rows[0], ["staging"])).toBe(false);
    expect(statusFilter.matcher(rows[1], ["staging"])).toBe(true);
  });

  it.each([undefined, null, "", "   "])(
    "shows a list-only category placeholder for %j and keeps Uncategorized filtering",
    (category_name) => {
      const row = createSkill(detailId, "No category", { category_name });
      mockUseList.mockReturnValue({ data: [row] });
      mockSkillId = detailId;
      renderDashboard();
      const props = mockListingPageTemplate.mock.calls.at(-1)![0];
      const column = props.columns.find(
        (item: { id: string }) => item.id === "category",
      );
      expect(column.renderCell(row)).toBe("-");
      expect(column.renderCell({ ...row, category_name: "Support" })).toBe(
        "Support",
      );
      expect(column.sortValue(row)).toBe(
        category_name?.trim() || "No coworker",
      );
      const filter = props
        .filters([row])
        .find((item: { id: string }) => item.id === "category");
      if (category_name == null) {
        expect(filter.options).toContainEqual({
          label: "No coworker",
          value: "No coworker",
        });
        expect(filter.matcher(row, "No coworker")).toBe(true);
        expect(
          within(screen.getByRole("dialog")).getByText("No coworker"),
        ).toBeVisible();
      }
    },
  );

  it("keeps prompt failures local and supports retry in the expanded section", () => {
    mockSkillId = detailId;
    const refetch = jest.fn();
    mockUsePrompt.mockReturnValue({ isError: true, refetch });
    renderDashboard();
    const panel = within(screen.getByRole("dialog"));
    fireEvent.click(panel.getByRole("button", { name: "System Instruction" }));
    fireEvent.click(
      within(panel.getByRole("alert")).getByRole("button", { name: "Retry" }),
    );
    expect(refetch).toHaveBeenCalledTimes(1);
    // The failure stays inside the section: the rest of the drawer still shows.
    expect(panel.getByText("Last edit")).toBeVisible();
    const toggle = panel.getByRole("button", { name: "System Instruction" });
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("keeps ownership filters in the Coworker Skills consumer", () => {
    mockUseCapabilityContext.mockReturnValue({
      hasStudioRole: true,
      access: null,
      isLoading: false,
      error: null,
      refresh: jest.fn(),
      isSuperAdmin: true,
      owns: jest.fn(
        (entityType: string, entityId: string) =>
          entityType === "skill" && entityId === "skill-1",
      ),
      hasOwnership: jest.fn(() => true),
      canUsePolicy: jest.fn(() => true),
    });

    renderDashboard();

    const props = mockListingPageTemplate.mock.calls[0][0];
    const rows = props.source.selectRows(skills);
    const filters = props.filters(rows);
    const statusFilter = filters.find((filter: any) => filter.id === "status");
    const categoryFilter = filters.find(
      (filter: any) => filter.id === "category",
    );
    const ownershipFilter = filters.find(
      (filter: any) => filter.id === "owner",
    );

    expect(statusFilter.label).toBe("Status");
    expect(statusFilter.options.map((option: any) => option.value)).toEqual(
      SKILL_STATUS_VALUES,
    );
    expect(
      statusFilter.options.map((option: any) => option.label).sort(),
    ).toEqual([
      "Active",
      "Deactivated",
      "Draft",
      "Failed",
      "Pending",
      "Staging",
    ]);
    expect(categoryFilter.label).toBe("Coworker");
    expect(categoryFilter.options).toEqual([
      { label: "Amicus", value: "Amicus" },
      { label: "Journey", value: "Journey" },
      { label: "Kota", value: "Kota" },
    ]);
    expect(categoryFilter.matcher(rows[0], "Kota")).toBe(true);
    expect(categoryFilter.matcher(rows[0], "Journey")).toBe(false);
    expect(ownershipFilter.label).toBe("Ownership");
    expect(ownershipFilter.options).toEqual([
      { label: "All Coworker Skills", value: "all" },
      { label: "My Coworker Skills", value: "mine" },
    ]);
    expect(ownershipFilter.value).toBe("mine");
    expect(ownershipFilter.matcher(rows[1], "all")).toBe(true);
    expect(ownershipFilter.matcher(rows[0], "mine")).toBe(true);
    expect(ownershipFilter.matcher(rows[1], "mine")).toBe(false);
  });
});
