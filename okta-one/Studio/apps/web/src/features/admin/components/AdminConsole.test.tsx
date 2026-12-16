import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  StudioApiError,
  apiClient,
  type SkillAuditLogEntry,
  type SkillResponse,
} from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import { adminTranslations as t } from "../translations";
import { AdminConsole } from "./AdminConsole";
import { trackPendoEvent } from "@/lib/pendo";

jest.mock("@/lib/pendo", () => ({ trackPendoEvent: jest.fn() }));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

const mockInvalidate = jest.fn().mockResolvedValue(undefined);
jest.mock("@tanstack/react-query", () => ({
  useQueryClient: () => ({ invalidateQueries: mockInvalidate }),
}));

jest.mock("@/lib/apiClient", () => {
  const actual = jest.requireActual("@/lib/apiClient");
  return {
    ...actual,
    apiClient: {
      rbac: {
        useAddSkillOwner: jest.fn(),
        useGrantSuperAdmin: jest.fn(),
        useRemoveSkillOwner: jest.fn(),
        useRevokeSuperAdmin: jest.fn(),
        useSkillOwners: jest.fn(),
        useSuperAdmins: jest.fn(),
      },
      skills: {
        useAuditLog: jest.fn(),
        useDeactivate: jest.fn(),
        useList: jest.fn(),
        useActivate: jest.fn(),
        useMakeDraft: jest.fn(),
        useMarkFailed: jest.fn(),
        useReactivate: jest.fn(),
        useUpdate: jest.fn(),
      },
    },
  };
});

// The listing section is covered by its own tests; here it just exposes rows and row actions
// so these tests are about what the console does with them.
jest.mock("@/components/common/listing/organisms/ListingTableSection", () => ({
  ListingTableSection: ({ config }: any) => {
    const rows = config.source.selectRows(config.source.useList().data ?? []);
    return (
      <div data-testid="rows">
        {rows.map((row: any) => (
          <div
            data-testid={`row-${config.getRowId(row)}`}
            key={config.getRowId(row)}
          >
            {config.columns.map((column: any) => (
              <span key={column.id}>
                {column.renderCell
                  ? column.renderCell(row)
                  : String(column.accessor?.(row) ?? "")}
              </span>
            ))}
          </div>
        ))}
      </div>
    );
  },
}));

jest.mock("@okta/odyssey-react-mui/labs", () => ({
  PageTemplate: ({ children, title }: any) => (
    <section>
      <h1>{title}</h1>
      {children}
    </section>
  ),
}));

jest.mock("@okta/odyssey-react-mui", () => ({
  Box: ({ children, component: C = "div", sx: _sx, ...p }: any) => (
    <C {...p}>{children}</C>
  ),
  Button: ({ isDisabled, label, onClick, type }: any) => (
    <button
      disabled={isDisabled}
      onClick={onClick}
      type={type ?? "button"}
    >
      {label}
    </button>
  ),
  Callout: ({ text, title }: any) => (
    <div role="alert">
      {title}
      {text}
    </div>
  ),
  DatePicker: ({ label, onInputChange, value }: any) => (
    <label>
      {label}
      <input
        onChange={(event) => onInputChange(event.target.value)}
        value={value}
      />
    </label>
  ),
  Dialog: ({
    children,
    isOpen,
    primaryCallToActionComponent,
    secondaryCallToActionComponent,
    title,
  }: any) =>
    isOpen ? (
      <div role="dialog">
        <h2>{title}</h2>
        {children}
        {secondaryCallToActionComponent}
        {primaryCallToActionComponent}
      </div>
    ) : null,
  Link: ({ children, href }: any) => <a href={href}>{children}</a>,
  MenuButton: ({ ariaLabel, children }: any) => (
    <div aria-label={ariaLabel}>{children}</div>
  ),
  MenuItem: ({ children, onClick }: any) => (
    <button onClick={onClick}>{children}</button>
  ),
  Paragraph: ({ children }: any) => <p>{children}</p>,
  Select: ({ label, onChange, options, value }: any) => (
    <label>
      {label}
      <select
        onChange={(event) =>
          onChange({ target: { value: event.target.value } })
        }
        value={value}
      >
        <option value="" />
        {options.map((option: any) => (
          <option
            key={option.value}
            value={option.value}
          >
            {option.text}
          </option>
        ))}
      </select>
    </label>
  ),
  Status: ({ label }: any) => <span>{label}</span>,
  Tabs: ({ onChange, tabs, value }: any) => (
    <div>
      <div role="tablist">
        {tabs.map((tab: any) => (
          <button
            aria-selected={tab.value === value}
            key={tab.value}
            onClick={() => onChange({}, tab.value)}
            role="tab"
          >
            {tab.label}
          </button>
        ))}
      </div>
      {tabs.find((tab: any) => tab.value === value)?.children}
    </div>
  ),
  TextField: ({ errorMessage, label, onChange, value }: any) => (
    <label>
      {label}
      <input
        onChange={onChange}
        value={value}
      />
      {errorMessage ? <span role="alert">{errorMessage}</span> : null}
    </label>
  ),
}));

jest.mock("@/components/common/feedback", () => ({
  DismissibleCallout: ({ onClose, closeLabel, role, text }: any) => (
    <div role={role}>
      {text}
      {onClose ? <button onClick={onClose}>{closeLabel}</button> : null}
    </div>
  ),
}));

const skill = (overrides: Partial<SkillResponse>): SkillResponse => ({
  created_at: "2026-01-01T00:00:00Z",
  owners: [],
  skill_description: "description",
  skill_id: "id",
  skill_name: "name",
  status: "draft",
  updated_at: "2026-01-01T00:00:00Z",
  ...overrides,
});

const active = skill({
  skill_id: "sales",
  skill_name: "sales",
  status: "active",
});
const clone = skill({
  skill_id: "sales-clone",
  skill_name: "sales-clone",
  source_skill_id: "sales",
  source_skill_name: "sales",
  status: "draft",
});
const retired = skill({
  skill_id: "old",
  skill_name: "old-agent",
  status: "deactivated",
});

const mutation = (name: string, impl = jest.fn().mockResolvedValue({})) => ({
  [name]: impl,
  isPending: false,
});

const mocks = {
  addSkillOwner: jest.fn(),
  deactivate: jest.fn(),
  fetchNextAuditPage: jest.fn(),
  grantSuperAdmin: jest.fn(),
  activate: jest.fn(),
  makeDraft: jest.fn(),
  markFailed: jest.fn(),
  updateStatus: jest.fn(),
  reactivate: jest.fn(),
  removeSkillOwner: jest.fn(),
  revokeSuperAdmin: jest.fn(),
};

const auditEntry: SkillAuditLogEntry = {
  action: "skill.update",
  audit_id: 9,
  changed_at: "2026-10-20T15:30:00Z",
  changed_by: "builder@okta.com",
  changes: {
    status: { from: "draft", to: "active" },
    system_prompt: { changed: true },
  },
  skill_id: "sales",
  skill_name: "sales",
};

function setCapability(isSuperAdmin: boolean, isLoading = false) {
  (useCapabilityContext as jest.Mock).mockReturnValue({
    isLoading,
    isSuperAdmin,
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  Object.values(mocks).forEach((fn) => fn.mockReset().mockResolvedValue({}));
  setCapability(true);
  (apiClient.skills.useList as jest.Mock).mockReturnValue({
    data: [active, clone, retired],
  });
  (apiClient.skills.useAuditLog as jest.Mock).mockReturnValue({
    data: { pages: [{ items: [auditEntry], next_cursor: 7 }] },
    fetchNextPage: mocks.fetchNextAuditPage,
    hasNextPage: true,
    isFetchingNextPage: false,
  });
  (apiClient.skills.useDeactivate as jest.Mock).mockReturnValue(
    mutation("deactivate", mocks.deactivate),
  );
  (apiClient.skills.useReactivate as jest.Mock).mockReturnValue(
    mutation("reactivate", mocks.reactivate),
  );
  (apiClient.skills.useActivate as jest.Mock).mockReturnValue(
    mutation("activate", mocks.activate),
  );
  (apiClient.skills.useMakeDraft as jest.Mock).mockReturnValue(
    mutation("makeDraft", mocks.makeDraft),
  );
  (apiClient.skills.useMarkFailed as jest.Mock).mockReturnValue(
    mutation("markFailed", mocks.markFailed),
  );
  (apiClient.skills.useUpdate as jest.Mock).mockReturnValue(
    mutation("update", mocks.updateStatus),
  );
  (apiClient.rbac.useSuperAdmins as jest.Mock).mockReturnValue({
    data: [
      { userId: "u1", email: "me@okta.com", displayName: "Me", isSelf: true },
      {
        userId: "u2",
        email: "other@okta.com",
        displayName: "Other",
        isSelf: false,
      },
    ],
  });
  (apiClient.rbac.useGrantSuperAdmin as jest.Mock).mockReturnValue(
    mutation("grantSuperAdmin", mocks.grantSuperAdmin),
  );
  (apiClient.rbac.useRevokeSuperAdmin as jest.Mock).mockReturnValue(
    mutation("revokeSuperAdmin", mocks.revokeSuperAdmin),
  );
  (apiClient.rbac.useSkillOwners as jest.Mock).mockReturnValue({
    data: [
      {
        userId: "o1",
        email: "owner@okta.com",
        displayName: "Owner",
        status: "active",
      },
    ],
  });
  (apiClient.rbac.useAddSkillOwner as jest.Mock).mockReturnValue(
    mutation("addSkillOwner", mocks.addSkillOwner),
  );
  (apiClient.rbac.useRemoveSkillOwner as jest.Mock).mockReturnValue(
    mutation("removeSkillOwner", mocks.removeSkillOwner),
  );
});

const apiError = (status: number, code: string) =>
  new StudioApiError(status, code, new Response(null, { status }), {
    detail: { code, message: "server wording" },
  });

const rowMenu = (rowId: string) => within(screen.getByTestId(`row-${rowId}`));

describe("access", () => {
  it("renders nothing actionable for someone who is not a Super Admin", () => {
    setCapability(false);
    render(<AdminConsole />);

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Super Admin access required",
    );
    expect(screen.queryByRole("tab")).not.toBeInTheDocument();
    expect(apiClient.skills.useList).not.toHaveBeenCalled();
  });

  it("renders nothing while access is still loading", () => {
    setCapability(false, true);
    const { container } = render(<AdminConsole />);

    expect(container).toBeEmptyDOMElement();
  });

  it("offers the four sections to a Super Admin", () => {
    render(<AdminConsole />);

    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
      t.tabs.lifecycle(),
      t.tabs.superAdmins(),
      t.tabs.owners(),
      t.tabs.auditLog(),
    ]);
  });
});

describe("agent lifecycle", () => {
  it("offers only the actions that can succeed for each agent", () => {
    render(<AdminConsole />);

    // An active agent can go back to draft or be deactivated, but is already active.
    const activeRow = rowMenu("sales");
    expect(activeRow.queryByText("Make active")).not.toBeInTheDocument();
    expect(activeRow.getByText("Make draft")).toBeInTheDocument();
    expect(activeRow.getByText("Deactivate")).toBeInTheDocument();
    expect(
      activeRow.queryByText("Reactivate as draft"),
    ).not.toBeInTheDocument();

    // A draft can be made active or deactivated, but is already a draft.
    const draftRow = rowMenu("sales-clone");
    expect(draftRow.getByText("Make active")).toBeInTheDocument();
    expect(draftRow.queryByText("Make draft")).not.toBeInTheDocument();
    expect(draftRow.getByText("Deactivate")).toBeInTheDocument();

    // A deactivated agent can only be reactivated.
    const retiredRow = rowMenu("old");
    expect(retiredRow.getByText("Reactivate as draft")).toBeInTheDocument();
    expect(retiredRow.queryByText("Deactivate")).not.toBeInTheDocument();
    expect(retiredRow.queryByText("Make active")).not.toBeInTheDocument();
    expect(retiredRow.queryByText("Make draft")).not.toBeInTheDocument();
  });

  it("asks for confirmation, stating the consequence, before deactivating", async () => {
    render(<AdminConsole />);

    fireEvent.click(rowMenu("sales").getByText("Deactivate"));

    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByRole("heading")).toHaveTextContent("Deactivate sales?");
    expect(dialog.getByText(/read-only/)).toBeInTheDocument();
    expect(mocks.deactivate).not.toHaveBeenCalled();

    fireEvent.click(dialog.getByRole("button", { name: "Deactivate" }));

    await waitFor(() => expect(mocks.deactivate).toHaveBeenCalledWith("sales"));
    expect(
      await screen.findByText("sales was deactivated."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(mockInvalidate).toHaveBeenCalled();
  });

  it("names the agent's new name after deactivating, and warns about the rename first", async () => {
    mocks.deactivate.mockResolvedValue({ skill_name: "sales-deprecated-2" });
    render(<AdminConsole />);

    fireEvent.click(rowMenu("sales").getByText("Deactivate"));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText(/-deprecated/)).toBeInTheDocument();
    fireEvent.click(dialog.getByRole("button", { name: "Deactivate" }));

    expect(
      await screen.findByText(
        'sales was deactivated and renamed "sales-deprecated-2".',
      ),
    ).toBeInTheDocument();
  });

  it("does nothing when the confirmation is cancelled", () => {
    render(<AdminConsole />);

    fireEvent.click(rowMenu("sales").getByText("Deactivate"));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(mocks.deactivate).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("says which agent it will replace before making a clone active", async () => {
    mocks.activate.mockResolvedValue({ skill_name: "sales" });
    render(<AdminConsole />);

    fireEvent.click(rowMenu("sales-clone").getByText("Make active"));

    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText(/renamed "sales-deprecated"/)).toBeInTheDocument();
    expect(dialog.getByText(/one step/)).toBeInTheDocument();

    fireEvent.click(dialog.getByRole("button", { name: "Make active" }));

    await waitFor(() =>
      expect(mocks.activate).toHaveBeenCalledWith("sales-clone"),
    );
    expect(
      await screen.findByText('sales is now active and replaced "sales".'),
    ).toBeInTheDocument();
  });

  it("just activates a draft that has no active parent", async () => {
    const standalone = skill({
      skill_id: "solo",
      skill_name: "solo",
      status: "draft",
    });
    (apiClient.skills.useList as jest.Mock).mockReturnValue({
      data: [standalone],
    });
    mocks.activate.mockResolvedValue({ skill_name: "solo" });
    render(<AdminConsole />);

    fireEvent.click(rowMenu("solo").getByText("Make active"));

    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.queryByText(/deprecated/)).not.toBeInTheDocument();
    fireEvent.click(dialog.getByRole("button", { name: "Make active" }));

    expect(await screen.findByText("solo is now active.")).toBeInTheDocument();
    expect(trackPendoEvent).toHaveBeenCalledWith(
      "coworker_skill_status_changed",
      expect.objectContaining({
        object_id: "solo",
        object_type: "coworker_skill",
        previous_status: "draft",
        new_status: "active",
      }),
    );
  });

  it("treats a parent that is no longer active as nothing to replace", async () => {
    (apiClient.skills.useList as jest.Mock).mockReturnValue({
      data: [{ ...active, status: "deactivated" }, clone],
    });
    mocks.activate.mockResolvedValue({ skill_name: "sales-clone" });
    render(<AdminConsole />);

    fireEvent.click(rowMenu("sales-clone").getByText("Make active"));

    expect(
      within(screen.getByRole("dialog")).queryByText(/renamed/),
    ).not.toBeInTheDocument();
  });

  it("confirms before sending an active agent back to draft", async () => {
    mocks.makeDraft.mockResolvedValue({ skill_name: "sales" });
    render(<AdminConsole />);

    fireEvent.click(rowMenu("sales").getByText("Make draft"));

    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByRole("heading")).toHaveTextContent(
      "Make sales a draft?",
    );
    expect(mocks.makeDraft).not.toHaveBeenCalled();
    fireEvent.click(dialog.getByRole("button", { name: "Make draft" }));

    await waitFor(() => expect(mocks.makeDraft).toHaveBeenCalledWith("sales"));
    expect(
      await screen.findByText("sales is now a draft."),
    ).toBeInTheDocument();
  });

  it("marks a skill in review as failed after confirming", async () => {
    (apiClient.skills.useList as jest.Mock).mockReturnValue({
      data: [skill({ skill_id: "rev", skill_name: "rev", status: "pending" })],
    });
    render(<AdminConsole />);

    fireEvent.click(rowMenu("rev").getByText("Mark as failed"));

    const dialog = within(screen.getByRole("dialog"));
    expect(mocks.markFailed).not.toHaveBeenCalled();
    fireEvent.click(dialog.getByRole("button", { name: "Mark as failed" }));

    await waitFor(() => expect(mocks.markFailed).toHaveBeenCalledWith("rev"));
    expect(
      await screen.findByText("rev was marked as failed."),
    ).toBeInTheDocument();
  });

  it("moves a draft to staging and a staging skill to review", async () => {
    (apiClient.skills.useList as jest.Mock).mockReturnValue({
      data: [
        skill({ skill_id: "d", skill_name: "d", status: "draft" }),
        skill({ skill_id: "s", skill_name: "s", status: "staging" }),
      ],
    });
    render(<AdminConsole />);

    fireEvent.click(rowMenu("d").getByText("Move to staging"));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Move to staging",
      }),
    );
    await waitFor(() =>
      expect(mocks.updateStatus).toHaveBeenCalledWith({
        skillId: "d",
        body: { status: "staging" },
      }),
    );

    fireEvent.click(rowMenu("s").getByText("Submit for review"));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Submit for review",
      }),
    );
    await waitFor(() =>
      expect(mocks.updateStatus).toHaveBeenCalledWith({
        skillId: "s",
        body: { status: "pending" },
      }),
    );
  });

  it("reactivates a deactivated agent as a draft", async () => {
    render(<AdminConsole />);

    fireEvent.click(rowMenu("old").getByText("Reactivate as draft"));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Reactivate as draft",
      }),
    );

    await waitFor(() => expect(mocks.reactivate).toHaveBeenCalledWith("old"));
    expect(
      await screen.findByText("old-agent was reactivated as a draft."),
    ).toBeInTheDocument();
  });

  it("keeps the dialog open and shows the reason when the server refuses", async () => {
    mocks.activate.mockRejectedValue(apiError(409, "STATUS_NOT_ACTIVATABLE"));
    render(<AdminConsole />);

    fireEvent.click(rowMenu("sales-clone").getByText("Make active"));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Make active",
      }),
    );

    expect(
      await within(screen.getByRole("dialog")).findByText(
        t.errors.byCode("STATUS_NOT_ACTIVATABLE"),
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    // The list is refreshed even on failure, since it may have been stale.
    expect(mockInvalidate).toHaveBeenCalled();
  });

  it("hands over to the owners tab for the chosen agent", async () => {
    render(<AdminConsole />);

    fireEvent.click(rowMenu("sales").getByText("Manage owners"));

    expect(screen.getByRole("tab", { name: t.tabs.owners() })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByLabelText(t.owners.agentLabel())).toHaveValue("sales");
  });
});

describe("Super Admins", () => {
  const open = () => {
    render(<AdminConsole />);
    fireEvent.click(screen.getByRole("tab", { name: "Super Admins" }));
  };

  it("marks the current user and will not let them remove themselves", () => {
    open();

    expect(rowMenu("u1").getByText(/Me \(you\)/)).toBeInTheDocument();
    expect(
      rowMenu("u1").getByRole("button", { name: "Remove" }),
    ).toBeDisabled();
    expect(rowMenu("u2").getByRole("button", { name: "Remove" })).toBeEnabled();
  });

  it("rejects an invalid email without calling the server", async () => {
    open();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Email address"), "not-an-email");
    await user.click(screen.getByRole("button", { name: "Grant Super Admin" }));

    expect(
      await screen.findByText("Enter a valid email address."),
    ).toBeInTheDocument();
    expect(mocks.grantSuperAdmin).not.toHaveBeenCalled();
  });

  it("grants Super Admin to a normalized email and reports it", async () => {
    mocks.grantSuperAdmin.mockResolvedValue({ granted: true });
    open();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Email address"), "  New@Okta.com ");
    await user.click(screen.getByRole("button", { name: "Grant Super Admin" }));

    await waitFor(() =>
      expect(mocks.grantSuperAdmin).toHaveBeenCalledWith("new@okta.com"),
    );
    expect(
      await screen.findByText("new@okta.com is now a Super Admin."),
    ).toBeInTheDocument();
  });

  it("says so when the person was already a Super Admin", async () => {
    mocks.grantSuperAdmin.mockResolvedValue({ granted: false });
    open();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Email address"), "a@okta.com");
    await user.click(screen.getByRole("button", { name: "Grant Super Admin" }));

    expect(
      await screen.findByText("a@okta.com was already a Super Admin."),
    ).toBeInTheDocument();
  });

  it("confirms before removing, and removes the right user", async () => {
    open();

    fireEvent.click(rowMenu("u2").getByRole("button", { name: "Remove" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(
      "Remove Super Admin from Other?",
    );
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Remove",
      }),
    );

    await waitFor(() =>
      expect(mocks.revokeSuperAdmin).toHaveBeenCalledWith("u2"),
    );
    expect(
      await screen.findByText("Other is no longer a Super Admin."),
    ).toBeInTheDocument();
  });

  it("surfaces the last-Super-Admin protection in the dialog", async () => {
    mocks.revokeSuperAdmin.mockRejectedValue(apiError(409, "LAST_SUPER_ADMIN"));
    open();

    fireEvent.click(rowMenu("u2").getByRole("button", { name: "Remove" }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Remove",
      }),
    );

    expect(
      await within(screen.getByRole("dialog")).findByText(
        t.errors.byCode("LAST_SUPER_ADMIN"),
      ),
    ).toBeInTheDocument();
  });
});

describe("agent owners", () => {
  const open = async (skillId = "sales") => {
    render(<AdminConsole />);
    fireEvent.click(screen.getByRole("tab", { name: t.tabs.owners() }));
    fireEvent.change(screen.getByLabelText(t.owners.agentLabel()), {
      target: { value: skillId },
    });
  };

  it("asks for an agent before showing anything", () => {
    render(<AdminConsole />);
    fireEvent.click(screen.getByRole("tab", { name: t.tabs.owners() }));

    expect(screen.getByText(t.owners.chooseAgent())).toBeInTheDocument();
    expect(
      screen.queryByLabelText("Owner email address"),
    ).not.toBeInTheDocument();
  });

  it("adds an owner to the chosen agent", async () => {
    mocks.addSkillOwner.mockResolvedValue({ granted: true });
    await open();
    const user = userEvent.setup();

    await user.type(
      screen.getByLabelText("Owner email address"),
      "New@Okta.com",
    );
    await user.click(screen.getByRole("button", { name: "Add owner" }));

    await waitFor(() =>
      expect(mocks.addSkillOwner).toHaveBeenCalledWith({
        email: "new@okta.com",
        skillId: "sales",
      }),
    );
    expect(
      await screen.findByText("new@okta.com is now an owner."),
    ).toBeInTheDocument();
  });

  it("confirms before removing an owner", async () => {
    await open();

    fireEvent.click(rowMenu("o1").getByRole("button", { name: "Remove" }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Remove",
      }),
    );

    await waitFor(() =>
      expect(mocks.removeSkillOwner).toHaveBeenCalledWith({
        skillId: "sales",
        userId: "o1",
      }),
    );
  });

  it("surfaces the last-owner protection in the dialog", async () => {
    mocks.removeSkillOwner.mockRejectedValue(apiError(409, "LAST_OWNER"));
    await open();

    fireEvent.click(rowMenu("o1").getByRole("button", { name: "Remove" }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Remove",
      }),
    );

    expect(
      await within(screen.getByRole("dialog")).findByText(
        t.errors.byCode("LAST_OWNER"),
      ),
    ).toBeInTheDocument();
  });

  it("is read-only for a deactivated agent", async () => {
    await open("old");

    expect(screen.getByText(t.owners.readOnly())).toBeInTheDocument();
    expect(
      screen.queryByLabelText("Owner email address"),
    ).not.toBeInTheDocument();
    expect(
      rowMenu("o1").getByRole("button", { name: "Remove" }),
    ).toBeDisabled();
  });
});

describe("audit log", () => {
  const open = () => {
    render(<AdminConsole />);
    fireEvent.click(screen.getByRole("tab", { name: t.tabs.auditLog() }));
  };

  it("lists changes with a readable summary", () => {
    open();

    const row = rowMenu("9");
    expect(row.getByText(t.auditLog.actions.update())).toBeInTheDocument();
    expect(row.getByText("builder@okta.com")).toBeInTheDocument();
    expect(
      row.getByText(t.auditLog.changes.changed("system_prompt")),
    ).toBeInTheDocument();
    expect(
      row.getByText(t.auditLog.changes.fromTo("status", "draft", "active")),
    ).toBeInTheDocument();
  });

  it("loads older changes on request", () => {
    open();

    fireEvent.click(
      screen.getByRole("button", { name: t.auditLog.loadMore() }),
    );

    expect(mocks.fetchNextAuditPage).toHaveBeenCalled();
  });

  it("applies filters only when asked", () => {
    open();
    expect(apiClient.skills.useAuditLog).toHaveBeenLastCalledWith({});

    fireEvent.change(screen.getByLabelText(t.auditLog.filters.changedBy()), {
      target: { value: " Builder@Okta.com " },
    });
    fireEvent.change(screen.getByLabelText(t.auditLog.filters.toDate()), {
      target: { value: "2026-10-20" },
    });
    expect(apiClient.skills.useAuditLog).toHaveBeenLastCalledWith({});

    fireEvent.click(
      screen.getByRole("button", { name: t.auditLog.filters.apply() }),
    );
    // `to` is exclusive on the server, so the picked day is included.
    expect(apiClient.skills.useAuditLog).toHaveBeenLastCalledWith({
      changed_by: "builder@okta.com",
      to: "2026-10-21T00:00:00.000Z",
    });

    fireEvent.click(
      screen.getByRole("button", { name: t.auditLog.filters.clear() }),
    );
    expect(apiClient.skills.useAuditLog).toHaveBeenLastCalledWith({});
  });

  it("blocks a date range that ends before it starts", () => {
    open();

    fireEvent.change(screen.getByLabelText(t.auditLog.filters.fromDate()), {
      target: { value: "2026-10-20" },
    });
    fireEvent.change(screen.getByLabelText(t.auditLog.filters.toDate()), {
      target: { value: "2026-10-01" },
    });

    expect(
      screen.getByRole("button", { name: t.auditLog.filters.apply() }),
    ).toBeDisabled();
  });
});
