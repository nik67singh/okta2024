import React from "react";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  HueNeutral50,
  HueNeutralWhite,
  TypographySizeBody,
} from "@okta/odyssey-design-tokens";
import type { SkillResponse } from "@/lib/apiClient";
import { apiClient } from "@/lib/apiClient";
import { translate } from "@/locales/translator";
import { getReviewerTestableSkills, PlayWithAgents } from "./PlayWithAgents";

const mockCreateThread = jest.fn();
const mockCreateReviewerThread = jest.fn();
const mockStreamRun = jest.fn();
const mockStreamReviewerRun = jest.fn();
const mockSubmitFeedback = jest.fn();
const mockThreadHistory = jest.fn();
const mockGetThreadInterrupt = jest.fn();
const mockThreads = jest.fn();
const mockSearchThreads = jest.fn();
const mockCanUsePolicy = jest.fn(() => true);
let mockAccess: any = {
  policies: { "chat:use": { skillNames: [] } },
};

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    access: mockAccess,
    canUsePolicy: mockCanUsePolicy,
  }),
}));

jest.mock("@/providers/Auth", () => ({
  useAuthContext: () => ({
    isAuthenticated: true,
    signIn: jest.fn(),
    signOut: jest.fn(),
    user: { displayName: "Sam Reviewer", email: "sam@okta.com" },
  }),
}));

jest.mock("@okta-one/conversation", () => ({
  normalizeHitlForm: (form: unknown) => form,
  ChatHistoryNavigation: ({
    entries,
    isLoading,
    isNewChatDisabled,
    onNewChat,
    onSelect,
  }: any) => (
    <nav
      aria-label="Chat history"
      data-loading={String(isLoading)}
    >
      <button
        disabled={isNewChatDisabled}
        onClick={onNewChat}
        type="button"
      >
        New chat
      </button>
      {entries.map((entry: any) => (
        <button
          key={entry.id}
          onClick={() => onSelect(entry)}
          type="button"
        >
          {entry.title}
        </button>
      ))}
    </nav>
  ),
  Conversation: ({
    thread,
    negativeFeedbackReasons,
    showRoutedSkill,
    misroutedFeedbackReason,
    feedbackAgentOptions,
    feedbackDisclaimer,
    onFeedbackSubmit,
    onHitlDecision,
    onHitlFormSubmit,
  }: {
    thread: {
      id: string;
      messages: {
        id: string;
        content: string;
        role?: string;
        routed_skill?: string | null;
        routed_skills?: string[] | null;
        source_list?: { uri: string; title: string }[] | null;
        thinking_steps?: { node: string; text: string }[] | null;
        hitl?: {
          type: string;
          title: string;
          summary: string;
          decisions: string[];
          form?: unknown;
        };
      }[];
    };
    negativeFeedbackReasons: string[];
    showRoutedSkill?: boolean;
    misroutedFeedbackReason?: string;
    feedbackAgentOptions?: { id: string; name: string }[];
    feedbackDisclaimer?: React.ReactNode;
    onFeedbackSubmit?: (
      threadId: string,
      messageId: string,
      question: string,
      answer: string,
      payload: {
        helpful: boolean;
        reasons?: string[];
        text?: string;
        correctAgentId?: string;
      },
    ) => Promise<void>;
    onHitlDecision?: (decision: string, displayText?: string) => void;
    onHitlFormSubmit?: (
      values: Record<string, string>,
      displayText: string,
      actionValue?: string,
    ) => void;
  }) => {
    const aiMessage = thread.messages.find((message) => message.role === "ai");
    const hitlMessage = thread.messages.find((message) => message.hitl);
    return (
      <div data-testid="conversation">
        {thread.messages.map((message) => message.content).join(" | ")}
        <span>{negativeFeedbackReasons.join(" | ")}</span>
        <div>{feedbackDisclaimer}</div>
        {showRoutedSkill &&
          thread.messages.map((message) =>
            message.role === "ai" &&
            (message.routed_skills?.length || message.routed_skill) ? (
              <span key={message.id}>
                Routed to:{" "}
                {(message.routed_skills?.length
                  ? message.routed_skills
                  : [message.routed_skill]
                ).join(", ")}
              </span>
            ) : null,
          )}
        {thread.messages.map((message) =>
          message.role === "ai" && message.thinking_steps?.length ? (
            <span key={`${message.content}-steps`}>
              {message.thinking_steps.map((step) => step.text).join(" | ")}
            </span>
          ) : null,
        )}
        {hitlMessage && (
          <div data-testid="hitl-card">
            <span>HITL: {hitlMessage.hitl?.type}</span>
            {onHitlDecision && (
              <button
                type="button"
                onClick={() => onHitlDecision("approve", "Approve")}
              >
                Approve
              </button>
            )}
            {onHitlFormSubmit && (
              <button
                type="button"
                onClick={() =>
                  onHitlFormSubmit(
                    { environment: "prod" },
                    "Submitted: prod",
                    "submit",
                  )
                }
              >
                Submit form
              </button>
            )}
          </div>
        )}
        {aiMessage &&
          onFeedbackSubmit &&
          misroutedFeedbackReason &&
          feedbackAgentOptions?.length && (
            <button
              type="button"
              onClick={() =>
                // The real FeedbackWidget catches a rejected submit and shows
                // its own error state.
                onFeedbackSubmit(
                  thread.id,
                  aiMessage.id,
                  "question",
                  "answer",
                  {
                    helpful: false,
                    reasons: misroutedFeedbackReason
                      ? [misroutedFeedbackReason]
                      : undefined,
                    correctAgentId: feedbackAgentOptions?.[0]?.id,
                  },
                )?.catch(() => undefined)
              }
            >
              Report misrouted feedback
            </button>
          )}
      </div>
    );
  },
}));

const mockMarkDisconnected = jest.fn();

jest.mock("@/features/connections/components/connect-okta-resources", () => ({
  ConnectOktaResources: React.forwardRef(function MockConnectOktaResources(
    {
      onStatusChange,
    }: {
      onStatusChange: (status: string) => void;
    },
    ref: React.Ref<{ markDisconnected: () => void }>,
  ) {
    React.useImperativeHandle(ref, () => ({
      markDisconnected: () => {
        mockMarkDisconnected();
        onStatusChange("disconnected");
      },
    }));
    return (
      <button onClick={() => onStatusChange("connected")}>Connect test</button>
    );
  }),
}));

const mockIsOktaOneAuthFailure = jest.fn(() => false);

jest.mock("@/lib/oktaOneApi", () => ({
  isOktaOneAuthFailure: () => mockIsOktaOneAuthFailure(),
  isOktaOneSessionMissing: () => false,
  oktaOneApi: {
    createThread: (...args: unknown[]) => mockCreateThread(...args),
    createReviewerThread: (...args: unknown[]) =>
      mockCreateReviewerThread(...args),
    streamRun: (...args: unknown[]) => mockStreamRun(...args),
    streamReviewerRun: (...args: unknown[]) => mockStreamReviewerRun(...args),
    threadHistory: (...args: unknown[]) => mockThreadHistory(...args),
    getThreadInterrupt: (...args: unknown[]) => mockGetThreadInterrupt(...args),
    threads: (...args: unknown[]) => mockThreads(...args),
    searchThreads: (...args: unknown[]) => mockSearchThreads(...args),
  },
}));

jest.mock("@/lib/apiClient", () => ({
  StudioApiError: jest.requireActual("@/lib/studioApi/studioFetch")
    .StudioApiError,
  apiClient: {
    skills: { useList: jest.fn() },
    eval: {
      submitFeedback: (...args: unknown[]) => mockSubmitFeedback(...args),
    },
  },
  SubmitFeedbackRequestCategory: {
    inaccurate: "inaccurate",
    missing_content: "missing_content",
    slow_or_buggy: "slow_or_buggy",
    misrouted: "misrouted",
  },
}));

jest.mock("@/components/common/listing", () => ({
  PlainTextTooltip: function MockPlainTextTooltip({
    children,
    text,
  }: {
    children: React.ReactNode;
    text: string;
  }) {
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
}));

let mockSearchParams = new URLSearchParams();
let mockPathname = "/";
jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
  useRouter: () => ({ replace: jest.fn(), push: jest.fn() }),
  useSearchParams: () => mockSearchParams,
}));

jest.mock("@okta/odyssey-react-mui", () => ({
  ...jest.requireActual("@okta/odyssey-react-mui"),
  Button: ({
    ariaLabel,
    isDisabled,
    label,
    onClick,
    type = "button",
  }: {
    ariaLabel?: string;
    isDisabled?: boolean;
    label?: string;
    onClick?: () => void;
    type?: "button" | "submit" | "reset";
  }) => (
    <button
      aria-label={ariaLabel}
      disabled={isDisabled}
      onClick={onClick}
      type={type}
    >
      {label}
    </button>
  ),
  Drawer: ({
    children,
    isOpen,
    primaryCallToActionComponent,
    secondaryCallToActionComponent,
    title,
  }: {
    children?: React.ReactNode;
    isOpen?: boolean;
    primaryCallToActionComponent?: React.ReactNode;
    secondaryCallToActionComponent?: React.ReactNode;
    title?: string;
  }) =>
    isOpen ? (
      <div
        role="dialog"
        aria-label={title}
      >
        {children}
        {secondaryCallToActionComponent}
        {primaryCallToActionComponent}
      </div>
    ) : null,
  Status: ({ label }: { label: string }) => <span>{label}</span>,
}));

jest.mock("@okta/odyssey-react-mui/labs", () => ({
  DataView: ({
    getData,
    getRowId,
    hasRowSelection,
    onRowSelectionChange,
    rowSelection,
    tableLayoutOptions,
  }: any) => {
    const React = jest.requireActual<typeof import("react")>("react");
    const [rows, setRows] = React.useState<any[]>([]);

    React.useEffect(() => {
      setRows(getData({ page: 1, resultsPerPage: 20 }));
    }, [getData]);

    const selectedRows = rowSelection ?? {};

    return (
      <table>
        <tbody>
          {rows.map((row: any) => (
            <tr key={getRowId(row)}>
              {hasRowSelection && (
                <td>
                  <input
                    aria-label={`Select ${row.skill_name}`}
                    checked={Boolean(selectedRows[getRowId(row)])}
                    onChange={(event) =>
                      onRowSelectionChange?.({
                        ...selectedRows,
                        [getRowId(row)]: event.currentTarget.checked,
                      })
                    }
                    type="checkbox"
                  />
                </td>
              )}
              {tableLayoutOptions.columns.map((column: any) => (
                <td key={column.id}>
                  {column.Cell
                    ? column.Cell({ row: { original: row } })
                    : String(column.accessorFn?.(row) ?? "")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    );
  },
}));

const createSkill = (
  skillId: string,
  skillName: string,
  overrides: Partial<SkillResponse> = {},
): SkillResponse => ({
  created_at: "2026-01-01T00:00:00Z",
  created_by: "creator@example.com",
  skill_description: `${skillName} description`,
  skill_id: skillId,
  skill_name: skillName,
  status: "draft",
  tools: [],
  updated_at: "2026-01-01T00:00:00Z",
  ...overrides,
});

const mockUseList = apiClient.skills.useList as jest.Mock;

describe("getReviewerTestableSkills", () => {
  it("keeps active and staging skills while excluding non-testable lifecycle states", () => {
    const skills = [
      createSkill("active", "Active", { status: "active" }),
      createSkill("staging", "Staging", { status: "staging" }),
      createSkill("pending", "Pending", { status: "pending" }),
      createSkill("draft", "Draft", { status: "draft" }),
      createSkill("failed", "Failed", { status: "failed" }),
      createSkill("deactivated", "Deactivated", { status: "deactivated" }),
    ];

    expect(
      getReviewerTestableSkills(skills).map((skill) => skill.skill_id),
    ).toEqual(["active", "staging"]);
  });

  it("replaces an active source with its staging clone", () => {
    const skills = [
      createSkill("source", "Benefits", { status: "active" }),
      createSkill("clone", "Benefits update", {
        status: "staging",
        source_skill_id: "source",
      }),
      createSkill("unrelated", "IT support", { status: "active" }),
    ];

    expect(
      getReviewerTestableSkills(skills).map((skill) => skill.skill_id),
    ).toEqual(["clone", "unrelated"]);
  });

  it("keeps an active source when its clone is not in staging", () => {
    const skills = [
      createSkill("source", "Benefits", { status: "active" }),
      createSkill("pending-clone", "Benefits update", {
        status: "pending",
        source_skill_id: "source",
      }),
    ];

    expect(
      getReviewerTestableSkills(skills).map((skill) => skill.skill_id),
    ).toEqual(["source"]);
  });

  it("keeps sibling staging clones while excluding their active source", () => {
    const skills = [
      createSkill("source", "Benefits", { status: "active" }),
      createSkill("clone-1", "Benefits update A", {
        status: "staging",
        source_skill_id: "source",
      }),
      createSkill("clone-2", "Benefits update B", {
        status: "staging",
        source_skill_id: "source",
      }),
    ];

    expect(
      getReviewerTestableSkills(skills).map((skill) => skill.skill_id),
    ).toEqual(["clone-1", "clone-2"]);
  });
});

beforeEach(() => {
  jest.clearAllMocks();
  mockCanUsePolicy.mockReturnValue(true);
  mockAccess = { policies: { "chat:use": { skillNames: [] } } };
  mockIsOktaOneAuthFailure.mockReturnValue(false);
  localStorage.clear();
  window.history.replaceState(null, "", "/");
  mockSearchParams = new URLSearchParams();
  mockPathname = "/";
  global.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
  Object.defineProperty(global.crypto, "randomUUID", {
    configurable: true,
    value: jest.fn(() => "00000000-0000-4000-8000-000000000000"),
  });
  mockCreateThread.mockResolvedValue({ thread_id: "thread-1" });
  mockCreateReviewerThread.mockResolvedValue({ thread_id: "thread-1" });
  mockStreamRun.mockImplementation(async function* () {});
  mockStreamReviewerRun.mockImplementation(async function* () {});
  mockThreadHistory.mockResolvedValue({
    messages: [
      {
        id: "human-1",
        role: "human",
        content: "How can you help?",
        timestamp: "2026-01-01T00:00:00Z",
      },
      {
        id: "message-1",
        role: "ai",
        content: "Agent response",
        timestamp: "2026-01-01T00:00:01Z",
        routed_skill: "Support agent",
        routed_skills: ["Support agent", "Benefits agent"],
        source_list: [{ uri: "https://example.com/doc", title: "Doc" }],
        thinking_steps: [
          { node: "router", text: "Looking it up" },
          { node: "responder", text: "Drafting" },
        ],
      },
    ],
  });
  mockSearchThreads.mockResolvedValue({
    results: [],
    total: 0,
    truncated: false,
  });
  mockThreads.mockResolvedValue({ threads: [] });
  mockGetThreadInterrupt.mockResolvedValue(null);
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent")],
    isLoading: false,
  });
});

it("keeps the stable SME shell visible while reviewer skills are loading", () => {
  mockUseList.mockReturnValue({ data: undefined, isLoading: true });

  render(<PlayWithAgents experience="reviewer" />);

  expect(screen.getByRole("status")).toHaveTextContent(
    translate("studio.evalNew.smeChat.loadingSkills"),
  );
  expect(
    screen.queryByRole("status", { name: "Loading chat" }),
  ).not.toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "Message input" })).toBeDisabled();
});

it("shows the Builder empty state while navigation loads independently", () => {
  render(<PlayWithAgents />);

  expect(
    screen.queryByRole("status", { name: "Loading chat" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("status", { name: "Loading chat history" }),
  ).toBeVisible();
  expect(
    screen.getByText(translate("studio.evalNew.playEmptyState.title")),
  ).toBeVisible();
});

it("uses a white Builder canvas and a neutral SME canvas", () => {
  const builder = render(<PlayWithAgents />);
  expect(
    screen.getByRole("region", { name: "Coworker skill chat" }),
  ).toHaveStyle({ backgroundColor: HueNeutralWhite });
  expect(
    document.querySelector('[data-se="listing-data-view-frame"]'),
  ).toHaveStyle({
    backgroundColor: HueNeutralWhite,
    borderWidth: 0,
  });

  builder.unmount();
  render(<PlayWithAgents experience="reviewer" />);
  expect(
    screen.getByRole("region", { name: "Coworker skill chat" }),
  ).toHaveStyle({ backgroundColor: HueNeutral50 });
});

it("checks the Okta One connection without flashing the disconnected prompt", () => {
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "active" })],
    isLoading: false,
  });

  render(<PlayWithAgents experience="reviewer" />);

  expect(
    screen.queryByRole("status", { name: "Loading chat" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByText(translate("studio.evalNew.smeChat.emptyTitle")),
  ).toBeVisible();
  expect(
    screen.getByRole("navigation", { name: "Chat history" }),
  ).toHaveAttribute("data-loading", "true");
  expect(
    screen.queryByText("Connect Okta One resources to start chatting."),
  ).not.toBeInTheDocument();
});

it("centers the disconnected message in the available chat area", () => {
  render(
    <PlayWithAgents
      connection={{
        controlRef: React.createRef(),
        status: "disconnected",
      }}
    />,
  );

  const emptyState = screen.getByTestId("disconnected-chat-empty-state");
  expect(emptyState).toHaveClass(
    "flex-1",
    "items-center",
    "justify-center",
    "text-center",
  );
  expect(
    screen.getByText("Connect Okta One resources to start chatting."),
  ).toHaveStyle({ fontSize: TypographySizeBody });
  expect(screen.getByText("No conversations yet")).toHaveStyle({
    fontSize: TypographySizeBody,
  });
});

it("shows message shimmers while a reviewer conversation is loading", async () => {
  let resolveHistory: (value: {
    messages: Array<{
      id: string;
      role: "human";
      content: string;
      timestamp: string;
    }>;
  }) => void = () => {};
  mockAccess = {
    policies: { "chat:use": { skillNames: ["Support agent"] } },
  };
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "active" })],
    isLoading: false,
  });
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-loading",
        title: "Loading conversation",
        title_status: "ready",
        updated_at: "2026-01-02T00:00:00Z",
        metadata: { pinned_skill_ids: ["skill-1"] },
      },
    ],
  });
  mockThreadHistory.mockReturnValue(
    new Promise((resolve) => {
      resolveHistory = resolve;
    }),
  );

  const { container } = render(<PlayWithAgents experience="reviewer" />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "Loading conversation" }),
  );

  expect(
    screen.getByRole("status", { name: "Loading conversation" }),
  ).toBeVisible();
  expect(
    container.querySelectorAll(".MuiSkeleton-root").length,
  ).toBeGreaterThan(5);

  resolveHistory({
    messages: [
      {
        id: "question-loaded",
        role: "human",
        content: "Loaded question",
        timestamp: "2026-01-02T00:00:00Z",
      },
    ],
  });
  expect(await screen.findByText("Loaded question")).toBeVisible();
});

it("uses the backend-owned thread and run APIs for the reviewer experience", async () => {
  mockAccess = {
    policies: {
      "chat:use": { skillNames: ["Support agent", "Pending agent"] },
    },
  };
  mockUseList.mockReturnValue({
    data: [
      createSkill("skill-1", "Support agent", { status: "active" }),
      createSkill("skill-2", "Pending agent", { status: "pending" }),
      createSkill("skill-3", "Unassigned staging agent", {
        status: "staging",
      }),
      createSkill("skill-4", "Draft agent", { status: "draft" }),
    ],
    isLoading: false,
  });

  render(<PlayWithAgents experience="reviewer" />);
  expect(
    screen.queryByRole("heading", { name: "Test coworker skills" }),
  ).not.toBeInTheDocument();
  expect(screen.queryByText("1 coworker skill")).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  expect(await screen.findByText("Start testing shared skills")).toHaveClass(
    "w-full",
    "text-center",
  );
  expect(screen.getByTestId("sme-chat-empty-state")).toHaveClass(
    "flex-1",
    "items-center",
    "justify-center",
  );
  fireEvent.change(screen.getByRole("textbox", { name: "Message input" }), {
    target: { value: "Can you help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() =>
    expect(mockCreateReviewerThread).toHaveBeenCalledWith("Can you help?"),
  );
  expect(mockCreateThread).not.toHaveBeenCalled();
  expect(mockStreamReviewerRun).toHaveBeenCalledWith("thread-1", {
    message: "Can you help?",
  });
  expect(mockStreamRun).not.toHaveBeenCalled();
  expect(window.location.pathname).toBe("/thread/thread-1");
  expect(screen.queryByText("Change coworker skills")).not.toBeInTheDocument();
  expect(screen.queryByText("1 coworker skill")).not.toBeInTheDocument();
});

it("does not send reviewer skill ids from the browser", async () => {
  mockUseList.mockReturnValue({
    data: [
      createSkill("source-skill", "Benefits advisor", { status: "active" }),
      createSkill("staging-clone", "Benefits advisor update", {
        status: "staging",
        source_skill_id: "source-skill",
      }),
      createSkill("other-active", "IT support", { status: "active" }),
    ],
    isLoading: false,
  });

  render(<PlayWithAgents experience="reviewer" />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.change(screen.getByRole("textbox", { name: "Message input" }), {
    target: { value: "What benefits are available?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() =>
    expect(mockCreateReviewerThread).toHaveBeenCalledWith(
      "What benefits are available?",
    ),
  );
  expect(mockStreamReviewerRun).toHaveBeenCalledWith("thread-1", {
    message: "What benefits are available?",
  });
  expect(mockCreateThread).not.toHaveBeenCalled();
  expect(mockStreamRun).not.toHaveBeenCalled();
});

it("does not allow reviewer chat when only pending skills are available", async () => {
  mockAccess = {
    policies: { "chat:use": { skillNames: ["Pending agent"] } },
  };
  mockUseList.mockReturnValue({
    data: [createSkill("skill-2", "Pending agent", { status: "pending" })],
    isLoading: false,
  });
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-history",
        title: "Previous review",
        title_status: "ready",
        updated_at: "2026-01-02T00:00:00Z",
        metadata: {},
      },
    ],
  });

  render(<PlayWithAgents experience="reviewer" />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(
    await screen.findByText("No coworker skills available for testing"),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: "New chat" })).toBeDisabled();
  expect(screen.getByRole("textbox", { name: "Message input" })).toBeDisabled();
  fireEvent.click(
    await screen.findByRole("button", { name: "Previous review" }),
  );
  expect(await screen.findByTestId("conversation")).toBeVisible();
});

it("selects an expert agent through the drawer", async () => {
  const user = userEvent.setup();
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  const newChatTitle = await screen.findByTestId("new-chat-title");
  expect(newChatTitle).toHaveTextContent("New chat");
  const agentCountLabel = await screen.findByText("1 coworker skill selected");
  expect(agentCountLabel).toBeVisible();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Select coworker skills" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByText("Choose coworker skills to start testing"),
  ).not.toBeInTheDocument();

  expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  await user.hover(agentCountLabel);
  expect(await screen.findByRole("tooltip")).toHaveTextContent("Support agent");

  fireEvent.click(screen.getByRole("button", { name: "New chat" }));

  expect(
    screen.queryByText("1 coworker skill selected"),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Select coworker skills" }),
  ).toBeVisible();
});

it("does not allow chat when the environment policy denies it", async () => {
  mockCanUsePolicy.mockReturnValue(false);
  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  expect(screen.getByText(/Chat is restricted/)).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Send message" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("textbox", { name: "Message input" }),
  ).not.toBeInTheDocument();
  expect(mockCreateThread).not.toHaveBeenCalled();
  expect(mockCreateReviewerThread).not.toHaveBeenCalled();
  expect(mockStreamRun).not.toHaveBeenCalled();
  expect(mockStreamReviewerRun).not.toHaveBeenCalled();
});

it("pre-selects the agent named by the skillId query param", async () => {
  mockSearchParams = new URLSearchParams({ skillId: "skill-1" });
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(await screen.findByTestId("new-chat-title")).toHaveTextContent(
    "New chat",
  );
  expect(screen.getByText("1 coworker skill selected")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Select coworker skills" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByText("Choose coworker skills to start testing"),
  ).not.toBeInTheDocument();
});

it("drops a skillId that doesn't match any loaded agent instead of chatting blind", async () => {
  mockSearchParams = new URLSearchParams({ skillId: "does-not-exist" });
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(
    await screen.findByRole("button", { name: "Select coworker skills" }),
  ).toBeVisible();
  expect(
    screen.getByText("Choose coworker skills to start testing"),
  ).toBeVisible();
  expect(screen.queryByText("1 coworker skill")).not.toBeInTheDocument();
});

it("drops a skillId that names a deactivated agent (BTGAI-3776)", async () => {
  mockSearchParams = new URLSearchParams({ skillId: "skill-1" });
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "deactivated" })],
    isLoading: false,
  });
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(
    await screen.findByRole("button", {
      name: translate("studio.evalNew.playEmptyState.selectAgentsButton"),
    }),
  ).toBeVisible();
  expect(screen.queryByText("1 Agent")).not.toBeInTheDocument();
});

it("shows a removable tag for each selected agent in the drawer", async () => {
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));

  expect(screen.getByText("Selected coworker skills (1)")).toBeVisible();
  const selectedAgents = screen.getByRole("list", {
    name: "Selected coworker skills",
  });
  expect(within(selectedAgents).getByText("Support agent")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Select all" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Select none" }),
  ).not.toBeInTheDocument();

  fireEvent.click(within(selectedAgents).getByTitle("Remove tag"));
  expect(
    screen.queryByRole("list", { name: "Selected coworker skills" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByText("Selected coworker skills (1)"),
  ).not.toBeInTheDocument();
});

it("discards drawer selection on cancel", async () => {
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(screen.getByText("Select a coworker skill")).toBeVisible();
});

it("keeps an expanded coworker selection after changing an existing thread", async () => {
  mockPathname = "/play/thread/thread-1";
  mockUseList.mockReturnValue({
    data: [
      createSkill("skill-1", "Support agent"),
      createSkill("skill-2", "Benefits agent"),
    ],
    isLoading: false,
  });
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Existing conversation",
        title_status: "ready",
        metadata: {
          user_sub: "user-1",
          channel: "web",
          pinned_skill_ids: ["skill-1"],
        },
      },
    ],
  });
  const pushStateSpy = jest.spyOn(window.history, "pushState");

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  expect(
    await screen.findByRole("heading", { name: "Existing conversation" }),
  ).toBeVisible();
  expect(
    await screen.findByText("How can you help? | Agent response"),
  ).toBeVisible();

  fireEvent.click(
    await screen.findByRole("button", { name: "Change coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Benefits agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  expect(await screen.findByText("2 coworker skills")).toBeVisible();
  expect(
    screen.getByRole("heading", { name: "Existing conversation" }),
  ).toBeVisible();
  expect(screen.getByTestId("conversation")).toHaveTextContent(
    "How can you help? | Agent response",
  );
  expect(pushStateSpy).not.toHaveBeenCalledWith(null, "", "/play");
  expect(mockThreadHistory).toHaveBeenCalledTimes(1);

  fireEvent.change(screen.getByLabelText("Message input"), {
    target: { value: "Can both skills help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() =>
    expect(mockStreamRun).toHaveBeenCalledWith("thread-1", {
      message: "Can both skills help?",
      pinned_skill_ids: ["skill-1", "skill-2"],
    }),
  );

  pushStateSpy.mockRestore();
});

it("renders package conversation messages with configured feedback options", async () => {
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "How can you help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => {
    expect(screen.getByTestId("conversation")).toHaveTextContent(
      "How can you help? | Agent response",
    );
  });
  expect(screen.getByTestId("conversation")).toHaveTextContent(
    "Not factually correct",
  );
  expect(screen.getByTestId("conversation")).toHaveTextContent(
    "Routed to: Support agent",
  );
  expect(screen.getByTestId("conversation")).toHaveTextContent(
    "Looking it up | Drafting",
  );
  expect(
    screen.getByRole("link", {
      name: "Okta’s Personnel and Job Candidate Privacy Notice",
    }),
  ).toHaveAttribute("href", "https://www.okta.com/legal/personnel-policy/");
  expect(
    screen.getByRole("link", {
      name: "Okta’s Personnel and Job Candidate Privacy Notice",
    }),
  ).toHaveAttribute("target", "_blank");
  expect(mockCreateThread).toHaveBeenCalledWith("How can you help?", [
    "skill-1",
  ]);
  expect(mockStreamRun).toHaveBeenCalledWith("thread-1", {
    message: "How can you help?",
    pinned_skill_ids: ["skill-1"],
  });
  expect(mockThreadHistory).toHaveBeenCalledWith("thread-1");
});

it("keeps Builder chat history visible during a response background refresh", async () => {
  mockPathname = "/play/thread/thread-1";
  mockThreads.mockResolvedValueOnce({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Existing conversation",
        title_status: "ready",
        metadata: {
          user_sub: "user-1",
          channel: "web",
          pinned_skill_ids: ["skill-1"],
        },
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(
    await screen.findByRole("button", { name: /Existing conversation/ }),
  ).toBeVisible();
  await screen.findByRole("heading", { name: "Existing conversation" });

  mockThreads.mockReturnValueOnce(new Promise(() => {}));
  fireEvent.change(screen.getByLabelText("Message input"), {
    target: { value: "A follow-up question" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() =>
    expect(mockStreamRun).toHaveBeenCalledWith("thread-1", {
      message: "A follow-up question",
      pinned_skill_ids: ["skill-1"],
    }),
  );
  expect(
    screen.getByRole("button", { name: /Existing conversation/ }),
  ).toBeVisible();
  expect(
    screen.queryByRole("status", { name: "Loading chat history" }),
  ).not.toBeInTheDocument();
});

it("marks the connection disconnected and blocks further sends when a chat send hits an okta-one auth failure", async () => {
  // eslint-disable-next-line require-yield -- must stay an async generator to match streamRun's for-await consumer
  mockStreamRun.mockImplementation(async function* () {
    throw new Error("401");
  });
  mockIsOktaOneAuthFailure.mockReturnValue(true);

  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "How can you help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => {
    expect(screen.getByTestId("conversation")).toHaveTextContent(
      "Not connected to Okta One. Reconnect, then try again.",
    );
  });
  expect(mockMarkDisconnected).toHaveBeenCalledTimes(1);

  // The mocked ConnectOktaResources' markDisconnected() re-fires
  // onStatusChange("disconnected") — the UI must reflect that by disabling
  // sending until the user reconnects, not just show the error message once.
  expect(screen.getByRole("button", { name: "Connect test" })).toBeVisible();
  fireEvent.change(screen.getByLabelText("Message input"), {
    target: { value: "Are you still there?" },
  });
  expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();

  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  expect(mockStreamRun).toHaveBeenCalledTimes(1);
});

it("submits misrouted feedback to Studio's eval feedback endpoint with the chosen agent", async () => {
  mockSubmitFeedback.mockResolvedValue({
    feedback_id: "feedback-1",
    created_at: "2026-01-01T00:00:00Z",
  });
  mockAccess = {
    policies: { "chat:use": { skillNames: ["Support agent"] } },
  };
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "active" })],
    isLoading: false,
  });
  render(<PlayWithAgents experience="reviewer" />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "How can you help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => {
    expect(screen.getByTestId("conversation")).toHaveTextContent(
      "How can you help? | Agent response",
    );
  });

  fireEvent.click(
    screen.getByRole("button", { name: "Report misrouted feedback" }),
  );

  await waitFor(() => {
    expect(mockSubmitFeedback).toHaveBeenCalledWith({
      thread_id: "thread-1",
      message_id: "message-1",
      helpful: false,
      category: "misrouted",
      detail: undefined,
      routed_skill_id: "skill-1",
      correct_skill_id: "skill-1",
      question: "question",
      answer: "answer",
      source_docs: [{ uri: "https://example.com/doc", title: "Doc" }],
    });
  });
});

it("shows Connect again when feedback fails because the okta-one session is gone", async () => {
  const { StudioApiError } = jest.requireActual("@/lib/studioApi/studioFetch");
  mockSubmitFeedback.mockRejectedValue(
    new StudioApiError(
      428,
      "Precondition Required",
      new Response(null, { status: 428 }),
    ),
  );
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));
  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "How can you help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));
  await waitFor(() => {
    expect(screen.getByTestId("conversation")).toHaveTextContent(
      "How can you help? | Agent response",
    );
  });

  fireEvent.click(
    screen.getByRole("button", { name: "Report misrouted feedback" }),
  );

  await waitFor(() => expect(mockMarkDisconnected).toHaveBeenCalledTimes(1));
});

it("exposes misroute feedback in the builder experience", async () => {
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));
  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "How can you help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => {
    expect(screen.getByTestId("conversation")).toHaveTextContent(
      "Agent response",
    );
  });
  expect(
    screen.getByRole("button", { name: "Report misrouted feedback" }),
  ).toBeVisible();
});

it("hands every routed skill of a reopened response to the conversation", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Chicago trip",
        title_status: "ready",
        metadata: {
          user_sub: "user-1",
          channel: "web",
          pinned_skill_ids: ["skill-1"],
        },
      },
    ],
  });
  mockThreadHistory.mockResolvedValue({
    messages: [
      {
        id: "human-1",
        role: "human",
        content: "Which office and how do I bill it?",
        timestamp: "2026-01-01T00:00:00Z",
      },
      {
        id: "ai-1",
        role: "ai",
        content: "Go to Chicago and file it under travel.",
        timestamp: "2026-01-01T00:00:01Z",
        routed_skill: "Pops",
        routed_skills: ["Pops", "Expense"],
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(await screen.findByRole("button", { name: /Chicago trip/i }));

  expect(await screen.findByText("Routed to: Pops, Expense")).toBeVisible();
});

it("supports a reopened response saved with only one routed skill", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Old chat",
        title_status: "ready",
        metadata: {
          user_sub: "user-1",
          channel: "web",
          pinned_skill_ids: ["skill-1"],
        },
      },
    ],
  });
  mockThreadHistory.mockResolvedValue({
    messages: [
      {
        id: "human-1",
        role: "human",
        content: "Reset my password",
        timestamp: "2026-01-01T00:00:00Z",
      },
      {
        id: "ai-1",
        role: "ai",
        content: "Open your settings.",
        timestamp: "2026-01-01T00:00:01Z",
        routed_skill: "Support agent",
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(await screen.findByRole("button", { name: /Old chat/i }));

  expect(await screen.findByText("Routed to: Support agent")).toBeVisible();
});

it("loads chat history from okta-one once connected", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Reset my password",
        title_status: "ready",
        metadata: { user_sub: "user-1", channel: "web" },
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(await screen.findByText("Reset my password")).toBeVisible();
  expect(mockThreads).toHaveBeenCalledWith({ limit: 50 });
});

it("retries an early history request after the connection becomes available", async () => {
  let rejectEarlyRequest: (reason: Error) => void = () => {};
  mockThreads
    .mockReturnValueOnce(
      new Promise((_, reject) => {
        rejectEarlyRequest = reject;
      }),
    )
    .mockResolvedValueOnce({ threads: [] });

  render(<PlayWithAgents />);

  await waitFor(() => expect(mockThreads).toHaveBeenCalledTimes(1));
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  await act(async () => {
    rejectEarlyRequest(new Error("Session is still connecting"));
  });

  await waitFor(() => expect(mockThreads).toHaveBeenCalledTimes(2));
});

it("keeps reviewer chat history visible during a background refresh", async () => {
  const initialThreads = [
    {
      thread_id: "thread-1",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
      title: "Reset my password",
      title_status: "ready" as const,
      metadata: {
        user_sub: "user-1",
        channel: "web",
        pinned_skill_ids: ["skill-1"],
      },
    },
  ];
  let resolveRefresh: (value: {
    threads: typeof initialThreads;
  }) => void = () => {};
  mockAccess = {
    policies: { "chat:use": { skillNames: ["Support agent"] } },
  };
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "active" })],
    isLoading: false,
  });
  mockThreads
    .mockResolvedValueOnce({ threads: initialThreads })
    .mockReturnValueOnce(
      new Promise((resolve) => {
        resolveRefresh = resolve;
      }),
    );

  render(<PlayWithAgents experience="reviewer" />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "Reset my password" }),
  );
  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "Can you clarify?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => expect(mockThreads).toHaveBeenCalledTimes(2));
  expect(
    screen.getByRole("navigation", { name: "Chat history" }),
  ).toHaveAttribute("data-loading", "false");
  expect(
    screen.getByRole("button", { name: "Reset my password" }),
  ).toBeVisible();

  await act(async () => {
    resolveRefresh({ threads: initialThreads });
  });

  expect(
    screen.getByRole("navigation", { name: "Chat history" }),
  ).toHaveAttribute("data-loading", "false");
  expect(
    screen.getByRole("button", { name: "Reset my password" }),
  ).toBeVisible();
});

it("uses a thread URL when a reviewer opens chat history", async () => {
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "active" })],
    isLoading: false,
  });
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-history",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Reset my password",
        title_status: "ready",
        metadata: { user_sub: "user-1", channel: "web" },
      },
    ],
  });

  render(<PlayWithAgents experience="reviewer" />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    await screen.findByRole("button", { name: "Reset my password" }),
  );

  expect(window.location.pathname).toBe("/thread/thread-history");
  await waitFor(() =>
    expect(mockThreadHistory).toHaveBeenCalledWith("thread-history"),
  );
});

it("uses a Play thread URL and shows its ID when a builder opens chat history", async () => {
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "active" })],
    isLoading: false,
  });
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-builder-history",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Builder conversation",
        title_status: "ready",
        metadata: { pinned_skill_ids: ["skill-1"] },
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    await screen.findByRole("button", { name: /Builder conversation/ }),
  );

  expect(window.location.pathname).toBe("/play/thread/thread-builder-history");
  expect(
    await screen.findByText("Thread ID: thread-builder-history"),
  ).toBeVisible();
  await waitFor(() =>
    expect(mockThreadHistory).toHaveBeenCalledWith("thread-builder-history"),
  );
});

it("keeps the Builder Play chat-history sidebar", () => {
  render(<PlayWithAgents />);

  expect(
    screen.getByRole("complementary", { name: "Chat history" }),
  ).toBeInTheDocument();
});

it("restores a builder conversation directly from its thread URL", async () => {
  mockPathname = "/play/thread/thread-builder-direct";
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "active" })],
    isLoading: false,
  });
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-builder-direct",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Direct builder conversation",
        title_status: "ready",
        metadata: { pinned_skill_ids: ["skill-1"] },
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  await waitFor(() =>
    expect(mockThreadHistory).toHaveBeenCalledWith("thread-builder-direct"),
  );
  expect(
    await screen.findByRole("heading", {
      name: "Direct builder conversation",
    }),
  ).toBeVisible();
  expect(screen.getByText("Thread ID: thread-builder-direct")).toBeVisible();
});

it("keeps polling when a delayed direct-thread entry still has a placeholder title", async () => {
  mockPathname = "/play/thread/thread-builder-pending";
  const pendingThreads = [
    {
      thread_id: "thread-builder-pending",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
      title: "New conversation",
      title_status: "pending" as const,
      metadata: { pinned_skill_ids: ["skill-1"] },
    },
  ];
  let resolveThreads: (value: {
    threads: typeof pendingThreads;
  }) => void = () => {};
  mockThreads.mockReturnValueOnce(
    new Promise((resolve) => {
      resolveThreads = resolve;
    }),
  );

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  await waitFor(() =>
    expect(mockThreadHistory).toHaveBeenCalledWith("thread-builder-pending"),
  );

  await act(async () => {
    resolveThreads({ threads: pendingThreads });
  });

  expect(await screen.findByTestId("conversation-title-loading")).toBeVisible();
  expect(
    within(
      screen.getByRole("region", { name: "Coworker skill chat" }),
    ).queryByText("New conversation"),
  ).not.toBeInTheDocument();
});

it("does not overwrite edited Builder pins when delayed history arrives", async () => {
  mockPathname = "/play/thread/thread-builder-edited";
  mockUseList.mockReturnValue({
    data: [
      createSkill("skill-1", "Support agent"),
      createSkill("skill-2", "Benefits agent"),
    ],
    isLoading: false,
  });
  const persistedThreads = [
    {
      thread_id: "thread-builder-edited",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
      title: "Existing conversation",
      title_status: "ready" as const,
      metadata: { pinned_skill_ids: ["skill-1"] },
    },
  ];
  let resolveThreads: (value: {
    threads: typeof persistedThreads;
  }) => void = () => {};
  mockThreads.mockReturnValueOnce(
    new Promise((resolve) => {
      resolveThreads = resolve;
    }),
  );

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  await waitFor(() =>
    expect(mockThreadHistory).toHaveBeenCalledWith("thread-builder-edited"),
  );

  fireEvent.click(
    await screen.findByRole("button", { name: "Change coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Benefits agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  await act(async () => {
    resolveThreads({ threads: persistedThreads });
  });
  expect(
    await screen.findByRole("heading", { name: "Existing conversation" }),
  ).toBeVisible();

  fireEvent.change(screen.getByLabelText("Message input"), {
    target: { value: "Can benefits help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() =>
    expect(mockStreamRun).toHaveBeenCalledWith("thread-builder-edited", {
      message: "Can benefits help?",
      pinned_skill_ids: ["skill-2"],
    }),
  );
});

it("restores a reviewer conversation directly from its thread URL", async () => {
  const writeText = jest.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });
  mockPathname = "/thread/thread-direct";
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "active" })],
    isLoading: false,
  });
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-direct",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Direct conversation",
        title_status: "ready",
        metadata: { user_sub: "user-1", channel: "web" },
      },
    ],
  });

  render(<PlayWithAgents experience="reviewer" />);
  expect(screen.getByTestId("chat-header-content").parentElement).toHaveClass(
    "md:min-h-[140px]",
    "md:pt-14",
  );
  expect(
    screen
      .getByTestId("chat-header-loading")
      .querySelectorAll(".MuiSkeleton-root"),
  ).toHaveLength(2);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  await waitFor(() =>
    expect(mockThreadHistory).toHaveBeenCalledWith("thread-direct"),
  );
  expect(
    await screen.findByRole("heading", { name: "Direct conversation" }),
  ).toBeVisible();

  fireEvent.click(screen.getByRole("button", { name: "Copy thread ID" }));
  expect(writeText).toHaveBeenCalledWith("thread-direct");
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Thread ID copied to clipboard",
  );

  fireEvent.click(screen.getByRole("button", { name: "New chat" }));
  expect(window.location.pathname).toBe("/");
  await waitFor(() => {
    expect(
      screen.queryByRole("heading", { name: "Direct conversation" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByTestId("conversation")).not.toBeInTheDocument();
  });
  expect(mockThreadHistory).toHaveBeenCalledTimes(1);
});

it("keeps one continuous shimmer while restoring a reviewer thread URL", async () => {
  let resolveHistory: (value: {
    messages: Array<{
      id: string;
      role: "human";
      content: string;
      timestamp: string;
    }>;
  }) => void = () => {};
  mockPathname = "/thread/thread-refresh";
  mockUseList.mockReturnValue({
    data: [createSkill("skill-1", "Support agent", { status: "active" })],
    isLoading: false,
  });
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-refresh",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Refresh conversation",
        title_status: "ready",
        metadata: { pinned_skill_ids: ["skill-1"] },
      },
    ],
  });
  mockThreadHistory.mockReturnValue(
    new Promise((resolve) => {
      resolveHistory = resolve;
    }),
  );

  render(<PlayWithAgents experience="reviewer" />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  await waitFor(() =>
    expect(mockThreadHistory).toHaveBeenCalledWith("thread-refresh"),
  );
  expect(screen.getByRole("status", { name: "Loading chat" })).toBeVisible();
  expect(
    screen.queryByText("Start testing shared skills"),
  ).not.toBeInTheDocument();

  resolveHistory({
    messages: [
      {
        id: "loaded-question",
        role: "human",
        content: "Loaded after refresh",
        timestamp: "2026-01-02T00:00:00Z",
      },
    ],
  });
  expect(await screen.findByText("Loaded after refresh")).toBeVisible();
});

it("shows the conversation title and pinned agent count for a history entry never opened in this session", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Reset my password",
        title_status: "ready",
        metadata: {
          user_sub: "user-1",
          channel: "web",
          pinned_skill_ids: ["skill-1"],
        },
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  const historyRow = await screen.findByRole("button", {
    name: /Reset my password/i,
  });
  expect(within(historyRow).getByText("Reset my password")).toBeVisible();
  expect(
    within(historyRow).getByText(
      "1 coworker skill, Last updated on 01/02/2026",
    ),
  ).toBeVisible();
});

it("filters chat history client-side by title", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "dental-result",
        title: "Dental benefits",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title_status: "ready",
        metadata: { pinned_skill_ids: ["skill-1"] },
      },
      {
        thread_id: "vpn-result",
        title: "VPN support",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-03T00:00:00Z",
        title_status: "ready",
        metadata: { pinned_skill_ids: ["skill-1"] },
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  expect(await screen.findByText("Dental benefits")).toBeVisible();
  expect(screen.getByText("VPN support")).toBeVisible();

  fireEvent.change(screen.getByPlaceholderText("Search keywords"), {
    target: { value: "DENTAL benefits" },
  });

  expect(screen.getByText("Dental benefits")).toBeVisible();
  expect(screen.queryByText("VPN support")).not.toBeInTheDocument();
  expect(mockSearchThreads).not.toHaveBeenCalled();

  fireEvent.change(screen.getByPlaceholderText("Search keywords"), {
    target: { value: "payroll" },
  });
  expect(screen.getByText("No matching conversations")).toBeVisible();
});

it("hides the message input until a coworker skill is selected (BTGAI-3889)", async () => {
  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(
    await screen.findByRole("button", { name: "Select coworker skills" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("textbox", { name: "Message input" }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Send message" }),
  ).not.toBeInTheDocument();
});

it("polls for a live-generated title and shows it once ready", async () => {
  jest.useFakeTimers({ advanceTimers: true });
  try {
    mockThreads.mockResolvedValue({ threads: [] });

    render(<PlayWithAgents />);
    fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
    fireEvent.click(
      screen.getByRole("button", { name: "Select coworker skills" }),
    );
    fireEvent.click(await screen.findByLabelText("Select Support agent"));
    fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

    fireEvent.change(await screen.findByLabelText("Message input"), {
      target: { value: "How can you help?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));

    await waitFor(() => {
      expect(screen.getByTestId("conversation")).toHaveTextContent(
        "How can you help? | Agent response",
      );
    });

    expect(
      await screen.findByTestId("conversation-title-loading"),
    ).toBeVisible();

    mockThreads.mockResolvedValue({
      threads: [
        {
          thread_id: "thread-1",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-02T00:00:00Z",
          title: "Contract liability review",
          title_status: "ready",
          metadata: {
            user_sub: "user-1",
            channel: "web",
            pinned_skill_ids: ["skill-1"],
          },
        },
      ],
    });

    await act(async () => {
      jest.advanceTimersByTime(5_000);
    });

    const chatPanel = screen.getByRole("region", {
      name: "Coworker skill chat",
    });
    expect(
      await within(chatPanel).findByText("Contract liability review"),
    ).toBeVisible();
    expect(
      screen.queryByTestId("conversation-title-loading"),
    ).not.toBeInTheDocument();
  } finally {
    jest.useRealTimers();
  }
});

it("gives up polling and shows a generic title if okta-one never finishes generating one", async () => {
  jest.useFakeTimers({ advanceTimers: true });
  try {
    mockThreads.mockResolvedValue({
      threads: [
        {
          thread_id: "thread-1",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-02T00:00:00Z",
          title: "",
          title_status: "pending",
          metadata: { user_sub: "user-1", channel: "web" },
        },
      ],
    });

    render(<PlayWithAgents />);
    fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
    fireEvent.click(
      screen.getByRole("button", { name: "Select coworker skills" }),
    );
    fireEvent.click(await screen.findByLabelText("Select Support agent"));
    fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

    fireEvent.change(await screen.findByLabelText("Message input"), {
      target: { value: "How can you help?" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));

    await waitFor(() => {
      expect(screen.getByTestId("conversation")).toHaveTextContent(
        "How can you help? | Agent response",
      );
    });

    expect(
      await screen.findByTestId("conversation-title-loading"),
    ).toBeVisible();

    await act(async () => {
      jest.advanceTimersByTime(35_000);
    });

    expect(await screen.findByText("Untitled conversation")).toBeVisible();
  } finally {
    jest.useRealTimers();
  }
});

it("collapses and expands the chat history sidebar", async () => {
  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(screen.getByRole("button", { name: "New chat" })).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Collapse history" }));

  expect(
    screen.queryByRole("button", { name: "New chat" }),
  ).not.toBeInTheDocument();
  const expandButton = screen.getByRole("button", { name: "Expand history" });
  expect(expandButton).toBeInTheDocument();

  fireEvent.click(expandButton);

  expect(screen.getByRole("button", { name: "New chat" })).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Expand history" }),
  ).not.toBeInTheDocument();
});

it("shows an error when chat history fails to load", async () => {
  mockThreads.mockRejectedValue(new Error("boom"));

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unable to load chat history. Refresh the page and try again.",
  );
  expect(screen.queryByText("boom")).not.toBeInTheDocument();
});

it("shows an error banner when the initial coworker skills fail to load", async () => {
  mockUseList.mockReturnValue({
    data: undefined,
    isError: true,
    isLoading: false,
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unable to load coworker skills. Refresh the page and try again.",
  );
});

it("shows an error banner when a conversation fails to load", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-failed",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Conversation that fails",
        title_status: "ready",
        metadata: {
          user_sub: "user-1",
          channel: "web",
          pinned_skill_ids: ["skill-1"],
        },
      },
    ],
  });
  mockThreadHistory.mockRejectedValue(new Error("private backend detail"));

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    await screen.findByRole("button", { name: /Conversation that fails/i }),
  );

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unable to load this conversation. Try again or select another conversation.",
  );
  expect(screen.queryByText("private backend detail")).not.toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "Message input" })).toBeDisabled();

  fireEvent.click(screen.getByRole("button", { name: "New chat" }));
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

it("does not pin a deactivated agent when a history thread is restored", async () => {
  mockUseList.mockReturnValue({
    data: [
      createSkill("skill-1", "Support agent"),
      createSkill("skill-2", "Retired agent", { status: "deactivated" }),
    ],
    isLoading: false,
  });
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Reset my password",
        title_status: "ready",
        metadata: {
          user_sub: "user-1",
          channel: "web",
          pinned_skill_ids: ["skill-1", "skill-2"],
        },
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    await screen.findByRole("button", { name: /Reset my password/i }),
  );
  await waitFor(() => expect(mockThreadHistory).toHaveBeenCalled());

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "Still there?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => {
    expect(mockStreamRun).toHaveBeenCalledWith("thread-1", {
      message: "Still there?",
      pinned_skill_ids: ["skill-1"],
    });
  });
});

const pinnedThread = {
  thread_id: "thread-1",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-02T00:00:00Z",
  title: "Reset my password",
  title_status: "ready",
  metadata: {
    user_sub: "user-1",
    channel: "web",
    pinned_skill_ids: ["skill-1", "skill-2"],
  },
};

const restorePinnedThread = async () => {
  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    await screen.findByRole("button", { name: /Reset my password/i }),
  );
  await waitFor(() => expect(mockThreadHistory).toHaveBeenCalled());
};

it("does not send a restored pin while the skills list is still loading", async () => {
  mockUseList.mockReturnValue({ data: undefined, isLoading: true });
  mockThreads.mockResolvedValue({ threads: [pinnedThread] });

  await restorePinnedThread();

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "Still there?" },
  });
  expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();
  fireEvent.keyDown(screen.getByLabelText("Message input"), { key: "Enter" });
  expect(mockStreamRun).not.toHaveBeenCalled();
});

it("does not send a restored pin when the skills list failed to load", async () => {
  mockUseList.mockReturnValue({
    data: undefined,
    isLoading: false,
    isError: true,
  });
  mockThreads.mockResolvedValue({ threads: [pinnedThread] });

  await restorePinnedThread();

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "Still there?" },
  });
  expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();
  expect(mockStreamRun).not.toHaveBeenCalled();
});

it.each([
  [
    "a plain decision",
    {
      type: "tool_approval",
      prompt: "Approve sending this email?",
      form: {
        title: "Review action",
        fields: [],
        actions: [{ id: "approve", label: "Approve", action: "approve" }],
      },
    },
    "Approve",
  ],
  [
    "a form submission",
    {
      type: "ask_user",
      prompt: "Which environment do you mean?",
      form: {
        title: "A few more details",
        fields: [
          {
            id: "environment",
            component_type: "input_text",
            label: "Which environment?",
          },
        ],
        actions: [{ id: "submit", label: "Submit", action: "submit" }],
      },
    },
    "Submit form",
  ],
])(
  "does not resume a restored paused thread with %s before the skills list has loaded",
  async (_name, interrupt, buttonName) => {
    mockUseList.mockReturnValue({ data: undefined, isLoading: true });
    mockThreads.mockResolvedValue({ threads: [pinnedThread] });
    mockGetThreadInterrupt.mockResolvedValue(interrupt);

    await restorePinnedThread();
    fireEvent.click(await screen.findByRole("button", { name: buttonName }));

    expect(mockStreamRun).not.toHaveBeenCalled();
  },
);

it("restores a conversation selected from chat history", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Support agent",
        title_status: "ready",
        metadata: { user_sub: "user-1", channel: "web" },
      },
    ],
  });
  mockThreadHistory.mockResolvedValue({
    messages: [
      {
        id: "human-1",
        role: "human",
        content: "Reset my password",
        timestamp: "2026-01-01T00:00:00Z",
      },
      {
        id: "ai-1",
        role: "ai",
        content: "Open your settings.",
        timestamp: "2026-01-01T00:00:01Z",
        routed_skill: "Support agent",
        routed_skills: ["Support agent", "Security agent"],
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  fireEvent.click(
    await screen.findByRole("button", { name: /Support agent/i }),
  );

  await waitFor(() => {
    expect(screen.getByTestId("conversation")).toHaveTextContent(
      "Reset my password | Open your settings.",
    );
  });
  expect(mockThreadHistory).toHaveBeenCalledWith("thread-1");
  expect(screen.getByTestId("conversation")).toHaveTextContent(
    "Routed to: Support agent, Security agent",
  );
});

it("renders the pending HITL form after a message triggers an interrupt, instead of silently going idle", async () => {
  mockGetThreadInterrupt.mockResolvedValue({
    type: "ask_user",
    prompt: "Which environment do you mean?",
    form: {
      title: "A few more details",
      fields: [
        {
          id: "environment",
          component_type: "input_text",
          label: "Which environment?",
        },
      ],
      actions: [{ id: "submit", label: "Submit", action: "submit" }],
    },
  });

  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "Deploy the service" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  const hitlCard = await screen.findByTestId("hitl-card");
  expect(hitlCard).toHaveTextContent("HITL: ask_user");
  expect(mockGetThreadInterrupt).toHaveBeenCalledWith("thread-1");
});

it("does not render a HITL card when the thread isn't paused", async () => {
  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "How can you help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => {
    expect(screen.getByTestId("conversation")).toHaveTextContent(
      "Agent response",
    );
  });
  expect(screen.queryByTestId("hitl-card")).not.toBeInTheDocument();
});

it("surfaces a non-404 getThreadInterrupt failure as an error, instead of silently treating it as not-paused", async () => {
  // getThreadInterrupt itself only maps 404 to null; a 500/network failure
  // rejects. If that rejection were swallowed by the caller, the chat would
  // show no AI reply and no error — the exact silent-idle bug this flow
  // exists to prevent — so it must surface through the normal error path.
  mockGetThreadInterrupt.mockRejectedValue(
    new Error("interrupt lookup failed"),
  );

  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "How can you help?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => {
    expect(screen.getByTestId("conversation")).toHaveTextContent(
      "Error: interrupt lookup failed",
    );
  });
  expect(screen.queryByTestId("hitl-card")).not.toBeInTheDocument();
});

it("surfaces a non-404 getThreadInterrupt failure when restoring a thread from history too", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Deploy the service",
        title_status: "ready",
        metadata: { user_sub: "user-1", channel: "web" },
      },
    ],
  });
  mockGetThreadInterrupt.mockRejectedValue(
    new Error("interrupt lookup failed"),
  );

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  fireEvent.click(
    await screen.findByRole("button", { name: /Deploy the service/i }),
  );

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unable to load this conversation. Try again or select another conversation.",
  );
  expect(screen.queryByText("interrupt lookup failed")).not.toBeInTheDocument();
});

it("resumes a paused thread with a plain decision when the user answers a tool_approval card", async () => {
  mockGetThreadInterrupt
    .mockResolvedValueOnce({
      type: "tool_approval",
      prompt: "Approve sending this email?",
      form: {
        title: "Review action",
        fields: [],
        actions: [{ id: "approve", label: "Approve", action: "approve" }],
      },
    })
    .mockResolvedValueOnce(null);

  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "Send the follow-up email" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await screen.findByTestId("hitl-card");
  mockStreamRun.mockClear();
  mockThreadHistory.mockClear();

  fireEvent.click(screen.getByRole("button", { name: "Approve" }));

  await waitFor(() => {
    expect(mockStreamRun).toHaveBeenCalledWith("thread-1", {
      message: "approve",
      pinned_skill_ids: ["skill-1"],
    });
  });
  expect(mockThreadHistory).toHaveBeenCalledWith("thread-1");
  await waitFor(() => {
    expect(screen.queryByTestId("hitl-card")).not.toBeInTheDocument();
  });
});

it("resumes a paused thread with form_values when the user submits a HITL form", async () => {
  mockGetThreadInterrupt
    .mockResolvedValueOnce({
      type: "ask_user",
      prompt: "Which environment do you mean?",
      form: {
        title: "A few more details",
        fields: [
          {
            id: "environment",
            component_type: "input_text",
            label: "Which environment?",
          },
        ],
        actions: [{ id: "submit", label: "Submit", action: "submit" }],
      },
    })
    .mockResolvedValueOnce(null);

  render(<PlayWithAgents />);

  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  fireEvent.click(await screen.findByLabelText("Select Support agent"));
  fireEvent.click(screen.getByRole("button", { name: "Start the Chat" }));

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "Deploy the service" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await screen.findByTestId("hitl-card");
  mockStreamRun.mockClear();
  mockThreadHistory.mockClear();

  fireEvent.click(screen.getByRole("button", { name: "Submit form" }));

  await waitFor(() => {
    expect(mockStreamRun).toHaveBeenCalledWith("thread-1", {
      message: "submit",
      form_values: { environment: "prod" },
      pinned_skill_ids: ["skill-1"],
    });
  });
  expect(mockThreadHistory).toHaveBeenCalledWith("thread-1");
  // The second getThreadInterrupt call (mocked above to resolve null) means
  // the run completed rather than pausing again, so the card is cleared.
  await waitFor(() => {
    expect(screen.queryByTestId("hitl-card")).not.toBeInTheDocument();
  });
});

it("restores a paused thread's pending HITL form from history, not just a live send", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Deploy the service",
        title_status: "ready",
        metadata: { user_sub: "user-1", channel: "web" },
      },
    ],
  });
  mockThreadHistory.mockResolvedValue({
    messages: [
      {
        id: "human-1",
        role: "human",
        content: "Deploy the service",
        timestamp: "2026-01-01T00:00:00Z",
      },
    ],
  });
  mockGetThreadInterrupt.mockResolvedValue({
    type: "ask_user",
    prompt: "Which environment do you mean?",
    form: {
      title: "A few more details",
      fields: [
        {
          id: "environment",
          component_type: "input_text",
          label: "Which environment?",
        },
      ],
      actions: [{ id: "submit", label: "Submit", action: "submit" }],
    },
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  fireEvent.click(
    await screen.findByRole("button", { name: /Deploy the service/i }),
  );

  const hitlCard = await screen.findByTestId("hitl-card");
  expect(hitlCard).toHaveTextContent("HITL: ask_user");
  expect(mockGetThreadInterrupt).toHaveBeenCalledWith("thread-1");
});

it("restores a conversation's pinned agents from a thread never opened in this session, same as a fresh chat", async () => {
  mockThreads.mockResolvedValue({
    threads: [
      {
        thread_id: "thread-1",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-02T00:00:00Z",
        title: "Reset my password",
        title_status: "ready",
        metadata: {
          user_sub: "user-1",
          channel: "web",
          pinned_skill_ids: ["skill-1"],
        },
      },
    ],
  });
  mockThreadHistory.mockResolvedValue({
    messages: [
      {
        id: "human-1",
        role: "human",
        content: "Reset my password",
        timestamp: "2026-01-01T00:00:00Z",
      },
      {
        id: "ai-1",
        role: "ai",
        content: "Open your settings.",
        timestamp: "2026-01-01T00:00:01Z",
        routed_skill: "Support agent",
      },
    ],
  });

  render(<PlayWithAgents />);
  fireEvent.click(screen.getByRole("button", { name: "Connect test" }));

  fireEvent.click(
    await screen.findByRole("button", { name: /Reset my password/i }),
  );

  await waitFor(() => {
    expect(screen.getByTestId("conversation")).toHaveTextContent(
      "Reset my password | Open your settings.",
    );
  });

  const chatPanel = screen.getByRole("region", { name: "Coworker skill chat" });
  expect(within(chatPanel).getByText("Reset my password")).toBeVisible();
  expect(within(chatPanel).getByText("1 coworker skill")).toBeVisible();
  expect(
    within(chatPanel).getByText("Last updated on 01/02/2026"),
  ).toBeVisible();
  expect(within(chatPanel).getByText("Thread ID: thread-1")).toBeVisible();
  expect(
    within(chatPanel).getByRole("button", { name: "Change coworker skills" }),
  ).toBeVisible();

  fireEvent.click(screen.getByRole("button", { name: "Collapse history" }));
  expect(within(chatPanel).getByText("1 coworker skill")).toBeVisible();
  expect(within(chatPanel).getByText("Thread ID: thread-1")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Expand history" }));

  fireEvent.change(await screen.findByLabelText("Message input"), {
    target: { value: "Anything else?" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send message" }));

  await waitFor(() => {
    expect(mockStreamRun).toHaveBeenCalledWith("thread-1", {
      message: "Anything else?",
      pinned_skill_ids: ["skill-1"],
    });
  });
});
