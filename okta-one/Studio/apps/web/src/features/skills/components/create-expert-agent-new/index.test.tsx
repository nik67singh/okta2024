import { useEffect, useState } from "react";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { apiClient } from "@/lib/apiClient";
import { CreateExpertAgentNew } from ".";

const mockRouterPush = jest.fn();
const mockLocationAssign = jest.fn();

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockRouterPush }),
}));

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    users: {
      useSearch: jest.fn(() => ({
        data: {
          users: [
            { fullName: "Victoria Garcia", email: "victoria.garcia@okta.com" },
          ],
        },
        isFetching: false,
        isError: false,
        refetch: jest.fn(),
      })),
    },
    skills: {
      nameExists: jest.fn(),
      useCreate: jest.fn(),
      useGenerateUtterances: jest.fn(),
      useListCategories: jest.fn(),
    },
    tools: {
      useList: jest.fn(),
    },
    rag: {
      useListCollections: jest.fn(),
    },
  },
}));
jest.mock("@/features/collections/useAllCollections", () => ({
  useAllCollections: jest.fn(),
}));
import { useAllCollections } from "@/features/collections/useAllCollections";

jest.mock("@tanstack/react-query", () => ({
  ...jest.requireActual("@tanstack/react-query"),
  useQueryClient: () => ({ invalidateQueries: jest.fn() }),
}));

jest.mock("@/providers/Auth", () => ({
  useAuthContext: jest.fn(() => ({
    user: { email: "adam.hochman@okta.com" },
  })),
}));

jest.mock("@okta/odyssey-react-mui", () => {
  const Box = ({
    children,
    component: Component = "div",
    sx,
    testId,
    ...props
  }: any) => (
    <Component
      data-testid={testId}
      {...props}
    >
      {children}
    </Component>
  );
  const TextField = ({
    ariaLabel,
    errorMessage,
    hint,
    HintLinkComponent,
    isFullWidth,
    isMultiline,
    inputRef,
    isOptional,
    label,
    onChange,
    value,
    ...props
  }: any) => {
    const Input = isMultiline ? "textarea" : "input";

    return (
      <label>
        {label}
        {hint ? (
          <span data-testid={`${label}-hint`}>
            {hint}
            {HintLinkComponent}
          </span>
        ) : null}
        <Input
          aria-label={ariaLabel ?? label}
          ref={inputRef}
          onChange={onChange}
          value={value}
          {...props}
        />
        {errorMessage ? <span role="alert">{errorMessage}</span> : null}
      </label>
    );
  };

  const Form = ({
    children,
    description,
    name,
    onSubmit,
    testId,
    title,
  }: any) => (
    <form
      aria-label={name}
      data-testid={testId}
      noValidate
      onSubmit={onSubmit}
    >
      {title ? <h2>{title}</h2> : null}
      {description ? <p>{description}</p> : null}
      {children}
    </form>
  );
  const Fieldset = ({ children, description, legend }: any) => (
    <fieldset>
      <legend>{legend}</legend>
      {description ? <p>{description}</p> : null}
      {children}
    </fieldset>
  );
  const Select = ({ errorMessage, label, onChange, options, value }: any) => (
    <label>
      {label}
      <select
        aria-label={label}
        onChange={onChange}
        value={value}
      >
        {options.map((option: any) => (
          <option
            key={option.value ?? option}
            value={option.value ?? option}
          >
            {option.text ?? option}
          </option>
        ))}
      </select>
      {errorMessage ? <span role="alert">{errorMessage}</span> : null}
    </label>
  );
  const heading =
    (Tag: "h1" | "h4" | "h5") =>
    ({ children }: any) => <Tag>{children}</Tag>;

  return {
    Box,
    Autocomplete: ({
      label,
      inputValue,
      onInputChange,
      options,
      getOptionLabel,
      onChange,
      value,
      filterOptions,
    }: any) => (
      <>
        <input
          aria-label={label}
          role="combobox"
          value={inputValue}
          onChange={(event) =>
            onInputChange(event, event.target.value, "input")
          }
        />
        <div role="listbox">
          {filterOptions(options).map((option: any) => (
            <button
              key={option.email}
              role="option"
              onClick={() => onChange(null, [...value, option])}
            >
              {getOptionLabel(option)}
            </button>
          ))}
        </div>
      </>
    ),
    CircularProgress: () => <span role="progressbar" />,
    Button: ({ ariaLabel, isDisabled, label, onClick, startIcon }: any) => (
      <button
        aria-label={ariaLabel}
        disabled={isDisabled}
        onClick={onClick}
        type="button"
      >
        {startIcon}
        {label}
      </button>
    ),
    Callout: ({ children, role, severity, text, title }: any) => (
      <div
        data-severity={severity}
        role={role}
      >
        {title ? <strong>{title}</strong> : null}
        {text ?? children}
      </div>
    ),
    Fieldset,
    Form,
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
    Heading1: heading("h1"),
    Heading4: heading("h4"),
    Heading5: heading("h5"),
    Radio: ({ isChecked, label, name, onChange, value }: any) => (
      <label>
        <input
          aria-label={label || `Select ${value}`}
          checked={isChecked}
          name={name}
          onChange={onChange}
          type="radio"
          value={value}
        />
        {label}
      </label>
    ),
    Status: ({ label }: any) => <span>{label}</span>,
    HintLink: ({ children, href, onClick, testId }: any) => (
      <a
        data-testid={testId}
        href={href}
        onClick={onClick}
      >
        {children}
      </a>
    ),
    IconWithTooltip: ({ testId, tooltipText }: any) => (
      <span
        aria-label={tooltipText}
        data-testid={testId ?? "icon-with-tooltip"}
      />
    ),
    Link: ({ children, href, icon, onClick }: any) => (
      <a
        href={href}
        onClick={onClick}
      >
        {icon}
        {children}
      </a>
    ),
    MenuButton: ({ ariaLabel, children }: any) => (
      <button
        aria-label={ariaLabel}
        type="button"
      >
        {children}
      </button>
    ),
    MenuItem: ({ children, isDisabled, onClick }: any) => (
      <span
        aria-disabled={isDisabled || undefined}
        onClick={isDisabled ? undefined : onClick}
        role="menuitem"
      >
        {children}
      </span>
    ),
    Paragraph: ({ children }: any) => <p>{children}</p>,
    Support: ({ children }: any) => <span>{children}</span>,
    Select,
    Subordinate: ({ children, ...props }: any) => (
      <span {...props}>{children}</span>
    ),
    TextField,
    Tooltip: ({ children, text }: any) => (
      <span aria-label={text}>{children}</span>
    ),
    Toast: ({ role, text }: any) => <div role={role}>{text}</div>,
    ToastStack: ({ children }: any) => <>{children}</>,
  };
});

jest.mock("@okta/odyssey-react-mui/icons", () => ({
  AddIcon: () => null,
  ArrowLeftIcon: () => null,
  CheckIcon: () => null,
  CloseIcon: () => null,
  DeleteIcon: () => null,
  EditIcon: () => null,
  InformationCircleIcon: () => null,
  MoreIcon: () => null,
  SparkleIcon: () => null,
}));

jest.mock("@okta/odyssey-react-mui/labs", () => ({
  DataView: ({
    additionalActionButton,
    currentPage = 1,
    getData,
    hasRowSelection,
    onRowSelectionChange,
    onPaginationChange,
    rowSelection,
    searchFieldLabel,
    tableLayoutOptions,
    totalRows,
    resultsPerPage = 5,
  }: any) => {
    const [search, setSearch] = useState("");
    const [page, setPage] = useState(1);
    const [rows, setRows] = useState<any[]>([]);
    const [detailPanel, setDetailPanel] = useState<React.ReactNode>();
    useEffect(() => setPage(currentPage), [currentPage]);
    useEffect(() => {
      onPaginationChange?.({ pageIndex: page, pageSize: resultsPerPage });
    }, [onPaginationChange, page, resultsPerPage]);
    const isMcpTable = tableLayoutOptions.columns.some(
      (column: any) => column.accessorKey === "serverName",
    );
    const isCollectionTable = tableLayoutOptions.columns.some(
      (column: any) => column.accessorKey === "collectionName",
    );
    const isOwnershipTable =
      tableLayoutOptions.columns[0]?.accessorKey === "name";

    useEffect(() => {
      if (isMcpTable) return;

      void Promise.resolve(getData({ page, resultsPerPage, search })).then(
        setRows,
      );
    }, [
      getData,
      isCollectionTable,
      isMcpTable,
      isOwnershipTable,
      page,
      resultsPerPage,
      search,
    ]);

    return (
      <section
        aria-label={
          rows.some((row) => row.toolName)
            ? "MCP tools table"
            : rows.some((row) => row.email)
              ? "Ownership table"
              : isCollectionTable
                ? "Data collections table"
                : "Utterances table"
        }
      >
        <div>
          <input
            aria-label={searchFieldLabel}
            onChange={(event) => {
              setPage(1);
              setSearch(event.target.value);
            }}
            value={search}
          />
          {additionalActionButton}
          <button
            onClick={() => setPage((currentPage) => currentPage + 1)}
            type="button"
          >
            Next page
          </button>
        </div>
        <output data-testid="utterance-total-rows">{totalRows}</output>
        {isOwnershipTable ? (
          <output data-testid="ownership-sorting-enabled">
            {String(
              Boolean(
                tableLayoutOptions.hasSorting &&
                tableLayoutOptions.columns[0]?.enableSorting &&
                tableLayoutOptions.columns[1]?.enableSorting,
              ),
            )}
          </output>
        ) : null}
        {isCollectionTable ? (
          <output data-testid="collection-sorting-enabled">
            {String(
              Boolean(
                tableLayoutOptions.hasSorting &&
                tableLayoutOptions.columns[1]?.enableSorting &&
                tableLayoutOptions.columns[2]?.enableSorting &&
                tableLayoutOptions.columns[3]?.enableSorting &&
                tableLayoutOptions.columns[4]?.enableSorting,
              ),
            )}
          </output>
        ) : null}
        {isMcpTable ? (
          <>
            <button
              aria-pressed={Boolean(rowSelection?.["service-now"])}
              onClick={() =>
                onRowSelectionChange?.({
                  "service-now": true,
                })
              }
              type="button"
            >
              Select MCP server
            </button>
          </>
        ) : null}
        {isCollectionTable ? (
          <button
            onClick={() =>
              setDetailPanel(
                tableLayoutOptions.renderDetailPanel?.({
                  row: { original: rows[0] },
                }),
              )
            }
            type="button"
          >
            Expand collection
          </button>
        ) : null}
        {detailPanel}
        {rows.map((row: any) => (
          <div key={row.id}>
            {hasRowSelection ? (
              <input
                aria-label={`Select ${row.utterance ?? row.toolName ?? row.collectionName}`}
                checked={Boolean(rowSelection?.[row.id])}
                name={isCollectionTable ? "collection-selection" : undefined}
                onChange={(event) => {
                  const nextSelection = { ...(rowSelection ?? {}) };
                  if (event.target.checked) {
                    nextSelection[row.id] = true;
                  } else {
                    delete nextSelection[row.id];
                  }
                  onRowSelectionChange?.(nextSelection);
                }}
                type={isCollectionTable ? "radio" : "checkbox"}
              />
            ) : null}
            {!isOwnershipTable && tableLayoutOptions.columns[0]?.Cell
              ? tableLayoutOptions.columns[0].Cell({
                  row: { original: row },
                })
              : (row.utterance ??
                row.toolName ??
                row.collectionName ??
                row.name)}
            {isOwnershipTable ? row.email : null}
            {isOwnershipTable && tableLayoutOptions.columns[2]?.Cell
              ? tableLayoutOptions.columns[2].Cell({
                  row: { original: row },
                })
              : null}
            {tableLayoutOptions.rowActionButtons?.(row)}
          </div>
        ))}
      </section>
    );
  },
  Layout: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

jest.mock("@/components/common/workflow-stepper/adapters/OinStepper", () => ({
  OinStepper: ({ activeStep, onChange, steps }: any) => (
    <nav>
      {steps.map((step: any, index: number) => (
        <button
          data-status={step.status}
          key={step.id}
          onClick={() => onChange(index)}
          type="button"
        >
          {step.label}
        </button>
      ))}
    </nav>
  ),
  OinStepperNavigation: ({ isNextDisabled, onNext, onPrevious }: any) => (
    <div>
      <button
        onClick={onPrevious}
        type="button"
      >
        Previous
      </button>
      <button
        disabled={isNextDisabled}
        onClick={onNext}
        type="button"
      >
        Next
      </button>
    </div>
  ),
}));

const categoryResponse = {
  data: [
    { category_id: "legal", category_name: "Legal", display_name: "Amicus" },
    { category_id: "support", category_name: "Support", display_name: "Kota" },
  ],
};

const mockUseListCategories = apiClient.skills.useListCategories as jest.Mock;
const mockUseCreate = apiClient.skills.useCreate as jest.Mock;
const mockUseGenerateUtterances = apiClient.skills
  .useGenerateUtterances as jest.Mock;
const mockUseListTools = apiClient.tools.useList as jest.Mock;
const mockUseAllCollections = useAllCollections as jest.Mock;

function fillRequiredProfile({
  categoryId = "legal",
  description = "Answers legal compliance questions.",
  skillName = "legal-compliance-advisor",
  systemInstruction = "Answer with accurate legal compliance guidance.",
}: {
  categoryId?: string;
  description?: string;
  skillName?: string;
  systemInstruction?: string;
} = {}) {
  fireEvent.change(screen.getByLabelText("Coworker skill name"), {
    target: { value: skillName },
  });
  fireEvent.change(screen.getByLabelText("Description"), {
    target: { value: description },
  });
  fireEvent.change(screen.getByLabelText("Coworker"), {
    target: { value: categoryId },
  });
  fireEvent.change(screen.getByLabelText("System instruction"), {
    target: { value: systemInstruction },
  });
}

async function saveDraftAndOpenCompletionDialog() {
  await completeRequiredWorkflowSteps();
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  await screen.findByTestId("choose-data-collections-step");
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  await screen.findByTestId("define-ownership-step");
  fireEvent.click(screen.getByRole("button", { name: "Next" }));

  return screen.findByRole("dialog");
}

async function completeRequiredWorkflowSteps() {
  fillRequiredProfile();
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  await screen.findByTestId("set-utterances-step");
  fireEvent.change(
    screen.getByPlaceholderText(
      "Type or paste utterances here. Separate multiple utterances with a new line",
    ),
    {
      target: {
        value: Array.from(
          { length: 10 },
          (_, index) => `Example utterance ${index + 1}`,
        ).join("\n"),
      },
    },
  );
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled(),
  );
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  await screen.findByTestId("choose-mcp-tools-step");
}

describe("CreateExpertAgentNew profile step", () => {
  const originalLocation = window.location;

  beforeAll(() => {
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { ...originalLocation, assign: mockLocationAssign },
    });
  });

  afterAll(() => {
    Object.defineProperty(window, "location", {
      configurable: true,
      value: originalLocation,
    });
  });
  beforeEach(() => {
    jest.mocked(apiClient.skills.nameExists).mockResolvedValue(false);
    mockUseCreate.mockReturnValue({
      create: jest.fn().mockResolvedValue({
        skill_id: "created-agent-id",
        skill_name: "legal-compliance-advisor",
      }),
      isPending: false,
    });
    mockUseListCategories.mockReturnValue(categoryResponse);
    mockUseGenerateUtterances.mockReturnValue({
      generateUtterances: jest.fn().mockResolvedValue([]),
      isPending: false,
    });
    mockUseListTools.mockReturnValue({
      data: [],
      isError: false,
      isLoading: false,
    });
    mockUseAllCollections.mockReturnValue({
      collections: [],
      error: null,
      loading: false,
    });
  });

  afterEach(() => {
    window.sessionStorage.clear();
    jest.clearAllMocks();
    mockRouterPush.mockClear();
    mockLocationAssign.mockClear();
  });

  it("keeps Next enabled and uses a non-native form validation flow", async () => {
    const { container } = render(<CreateExpertAgentNew />);

    await waitFor(() =>
      expect(mockUseListCategories).toHaveBeenCalledWith({
        staleTime: 5 * 60 * 1000,
      }),
    );

    expect(container.querySelector("form")).toHaveAttribute("novalidate");
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled();
  });

  it("renders the description guidance tooltip inside the description hint", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));

    const descriptionHint = screen.getByTestId("Description-hint");

    expect(descriptionHint).toHaveTextContent(
      "This is the most important field - it's how the system routes employee questions to your coworker skill. Be specific about what it handles.",
    );
    expect(
      within(descriptionHint).getByTestId(
        "expert-agent-description-guidance-tooltip",
      ),
    ).toHaveAccessibleName(
      'Good vs. Too Vague example: Good - "How many vacation days do I have left this year?" Too Vague - "Help me with time off"',
    );
  });

  it("shows draft saved next steps and can return to the agent list", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    const dialog = await saveDraftAndOpenCompletionDialog();

    expect(
      within(dialog).getByRole("heading", { name: "Draft saved" }),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText("Important next step(s)"),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(
        "Next, refine your utterances in the editor. You can check for collisions and update them as required.",
      ),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByRole("link", { name: "Run utterance collision" }),
    ).toHaveAttribute(
      "href",
      "/coworker-skills/created-agent-id/edit?step=set-utterances",
    );

    fireEvent.click(
      within(dialog).getByRole("button", { name: "Do it later" }),
    );

    expect(mockRouterPush).toHaveBeenCalledWith(
      "/coworker-skills?agent-name=legal-compliance-advisor&id=created-agent-id",
    );
  });

  it("opens the created coworker skill in edit mode from the draft saved dialog", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    const dialog = await saveDraftAndOpenCompletionDialog();

    fireEvent.click(
      within(dialog).getByRole("button", { name: "Continue to edit" }),
    );

    expect(mockLocationAssign).toHaveBeenCalledWith(
      "/coworker-skills/created-agent-id/edit?step=set-utterances",
    );
    expect(mockRouterPush).not.toHaveBeenCalledWith(
      "/coworker-skills/created-agent-id/edit?step=set-utterances",
    );
  });

  it("shows a save overlay while the coworker skill is being created", async () => {
    mockUseCreate.mockReturnValue({
      create: jest.fn(),
      isPending: true,
    });
    render(<CreateExpertAgentNew />);

    expect(
      await screen.findByTestId("create-expert-agent-saving"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Create coworker skill" }),
    ).toBeInTheDocument();
  });

  it("prefills generated skill details from the create wizard", async () => {
    window.sessionStorage.setItem(
      "oap:skill-prefill",
      JSON.stringify({
        category_name: "Legal",
        escalation_triggers: [],
        guardrails: [],
        sample_utterances: [
          "How do I handle a FedRAMP request?",
          "What is the HIPAA process?",
        ],
        skill_description: "Handles public sector compliance questions.",
        skill_name: "Public sector compliance",
        status: "new",
        tools_needed: [],
      }),
    );

    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    expect(screen.getByLabelText("Coworker skill name")).toHaveValue(
      "Public sector compliance",
    );
    expect(screen.getByLabelText("Description")).toHaveValue(
      "Handles public sector compliance questions.",
    );
    expect(screen.getByLabelText("Coworker")).toHaveValue("legal");
    await waitFor(() =>
      expect(window.sessionStorage.getItem("oap:skill-prefill")).toBeNull(),
    );

    fireEvent.change(screen.getByLabelText("System instruction"), {
      target: { value: "Answer compliance questions accurately." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(
      await screen.findByText("How do I handle a FedRAMP request?"),
    ).toBeInTheDocument();
    expect(screen.getByText("What is the HIPAA process?")).toBeInTheDocument();
    expect(screen.getByTestId("utterance-total-rows")).toHaveTextContent("2");
  });

  it("renders each workflow step in sequence", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    expect(
      screen.getByTestId("add-expert-agent-profile-step"),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("button", { name: "Set utterances" }),
    ).toBeInTheDocument();
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByTestId("set-utterances-step"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Generate with AI" }),
    ).toBeInTheDocument();
    expect(
      screen.getAllByLabelText(
        "AI can suggest a starting set, but be sure to add real questions employees have actually asked before submitting.",
      ).length,
    ).toBeGreaterThan(0);

    fireEvent.change(
      screen.getByPlaceholderText(
        "Type or paste utterances here. Separate multiple utterances with a new line",
      ),
      {
        target: {
          value: Array.from(
            { length: 10 },
            (_, index) => `Example utterance ${index + 1}`,
          ).join("\n"),
        },
      },
    );
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Next" })).toBeEnabled(),
    );
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByTestId("choose-mcp-tools-step"),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByTestId("choose-data-collections-step"),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByTestId("define-ownership-step"),
    ).toBeInTheDocument();
  });

  it("stores selected MCP servers in the workflow draft", async () => {
    const availableTools = [
      {
        id: "service-now",
        mcpServerName: "ServiceNow",
        name: "ServiceNow",
        status: "active",
        toolNames: ["prepare-hr-case"],
      },
    ];
    mockUseListTools.mockImplementation(() => ({
      data: availableTools,
      isError: false,
      isLoading: false,
    }));
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    await completeRequiredWorkflowSteps();
    expect(
      await screen.findByRole("button", { name: "Select MCP server" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Select MCP server" }));
    expect(
      screen.getByRole("button", { name: "Select MCP server" }),
    ).toHaveAttribute("aria-pressed", "true");
    // The parameters are not shown while creating a coworker skill (BTGAI-4145).
    expect(
      screen.queryByRole("button", { name: "Expand prepare-hr-case" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Parameters")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByTestId("choose-data-collections-step");
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    await screen.findByTestId("choose-mcp-tools-step");
    expect(
      screen.getByRole("button", { name: "Select MCP server" }),
    ).toHaveAttribute("aria-pressed", "true");
  });

  it("stores the selected data collection in the workflow draft", async () => {
    mockUseAllCollections.mockImplementation(() => ({
      collections: [
        {
          description: "HR reference data",
          details: [
            {
              datasource_name: "Employees API",
              datasource_type: "api",
              id: "employees-source",
              status: "ready",
            },
          ],
          id: "collection-1",
          name: "HR knowledge",
          status: "active",
        },
        {
          description: "Finance reference data",
          details: [{ name: "expenses" }],
          id: "collection-2",
          name: "Finance knowledge",
          status: "active",
        },
      ],
      error: null,
      loading: false,
    }));
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    await completeRequiredWorkflowSteps();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    const collectionRadios = await screen.findAllByRole("radio");
    expect(
      screen.getByRole("radio", { name: "Select HR knowledge" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("radio", { name: "Select Finance knowledge" }),
    ).toBeInTheDocument();
    fireEvent.click(collectionRadios[0]);
    fireEvent.click(collectionRadios[1]);
    expect(collectionRadios[0]).not.toBeChecked();
    expect(collectionRadios[1]).toBeChecked();
    expect(screen.getByTestId("collection-sorting-enabled")).toHaveTextContent(
      "true",
    );
    fireEvent.click(screen.getByRole("button", { name: "Expand collection" }));
    expect(screen.getByText("Employees API")).toBeInTheDocument();
    expect(screen.getByText("(ready)")).toBeInTheDocument();
    fireEvent.change(
      screen.getByRole("textbox", { name: "Search collections" }),
      {
        target: { value: "Finance" },
      },
    );
    await waitFor(() =>
      expect(screen.getByTestId("utterance-total-rows")).toHaveTextContent("1"),
    );
    fireEvent.change(
      screen.getByRole("textbox", { name: "Search collections" }),
      {
        target: { value: "" },
      },
    );

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByTestId("define-ownership-step");
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    await screen.findByTestId("choose-data-collections-step");
    expect(screen.getAllByRole("radio")[1]).toBeChecked();
  });

  it("protects the current user as primary owner and adds co-owners", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    await completeRequiredWorkflowSteps();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByTestId("choose-mcp-tools-step");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByTestId("choose-data-collections-step");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByTestId("define-ownership-step");
    expect(
      await screen.findByRole("region", { name: "Ownership table" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("ownership-sorting-enabled")).toHaveTextContent(
      "true",
    );
    expect(await screen.findByText("PRIMARY OWNER")).toBeInTheDocument();
    expect(screen.getByText("Owners (1)")).toBeInTheDocument();
    expect(
      screen.getByText("Define who owns and has access to this data source."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Remove Adam Hochman" }),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(screen.getAllByRole("dialog")[0]).toBeInTheDocument();
    expect(
      screen.getByRole("combobox", { name: "Search users" }),
    ).toHaveFocus();
    expect(
      screen.getByRole("button", { name: "Add co-owners" }),
    ).toBeDisabled();
    fireEvent.change(screen.getByRole("combobox", { name: "Search users" }), {
      target: { value: "victoria" },
    });
    fireEvent.click(
      await screen.findByRole("option", {
        name: "Victoria Garcia (victoria.garcia@okta.com)",
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Add co-owners" }));
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Remove Victoria Garcia" }),
      ).toBeInTheDocument(),
    );
    expect(screen.getAllByRole("status")[0]).toHaveTextContent(
      "Victoria Garcia (victoria.garcia@okta.com) has been added.",
    );
    fireEvent.change(
      screen.getByRole("textbox", { name: "Search by name or email" }),
      {
        target: { value: "victoria" },
      },
    );
    await waitFor(() =>
      expect(screen.getByTestId("utterance-total-rows")).toHaveTextContent("1"),
    );
    fireEvent.change(
      screen.getByRole("textbox", { name: "Search by name or email" }),
      {
        target: { value: "" },
      },
    );

    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    await screen.findByTestId("choose-data-collections-step");
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    await screen.findByTestId("choose-mcp-tools-step");
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    await screen.findByTestId("set-utterances-step");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByTestId("choose-mcp-tools-step");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByTestId("choose-data-collections-step");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByTestId("define-ownership-step");
    expect(
      screen.getByRole("button", { name: "Remove Victoria Garcia" }),
    ).toBeInTheDocument();
  });

  it("shows field errors and keeps the user on step one when nothing is entered", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    await waitFor(() => expect(screen.getAllByRole("alert")).toHaveLength(5));
    expect(
      screen.getByRole("button", { name: "Add coworker skill profile" }),
    ).toHaveAttribute("data-status", "danger");
    expect(
      screen.queryByRole("heading", { name: "Set utterances" }),
    ).not.toBeInTheDocument();
  });

  it.each([
    ["coworker skill name", { skillName: "" }],
    ["description", { description: "" }],
    ["category", { categoryId: "" }],
    ["system instruction", { systemInstruction: "" }],
  ])("blocks step two when the required %s is missing", async (_, missing) => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile(missing);
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(
      await screen.findByText(
        "Complete the required profile fields before continuing.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Set utterances" }),
    ).not.toBeInTheDocument();
  });

  it("clears validation errors and advances after the required fields are corrected", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByText(
      "Complete the required profile fields before continuing.",
    );

    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(
      await screen.findByRole("heading", { name: "Set utterances" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("checks the name on Next before the debounce expires and blocks duplicate names", async () => {
    jest.mocked(apiClient.skills.nameExists).mockResolvedValue(true);
    render(<CreateExpertAgentNew />);
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByText(
        "A coworker skill with this name already exists. Choose a different name.",
      ),
    ).toBeInTheDocument();
    expect(apiClient.skills.nameExists).toHaveBeenCalledWith(
      { skill_name: "legal-compliance-advisor", exclude_skill_id: undefined },
      undefined,
    );
    expect(screen.getByLabelText("Coworker skill name")).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Set utterances" }),
    ).not.toBeInTheDocument();

    jest.mocked(apiClient.skills.nameExists).mockResolvedValue(false);
    fireEvent.change(screen.getByLabelText("Coworker skill name"), {
      target: { value: "New agent" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByRole("heading", { name: "Set utterances" }),
    ).toBeInTheDocument();
  });

  it("keeps the user on the profile when name availability cannot be checked", async () => {
    jest
      .mocked(apiClient.skills.nameExists)
      .mockRejectedValue(new Error("Offline"));
    render(<CreateExpertAgentNew />);
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByText(
        "Unable to check coworker skill name availability. Try again before continuing.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "Set utterances" }),
    ).not.toBeInTheDocument();
  });

  it("allows empty optional fields after all required fields are entered", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(
      await screen.findByRole("heading", { name: "Set utterances" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Generate with AI" }),
    ).toBeInTheDocument();
  });

  it("adds newline-separated utterances to the workflow draft", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    fireEvent.change(
      screen.getByPlaceholderText(
        "Type or paste utterances here. Separate multiple utterances with a new line",
      ),
      {
        target: {
          value: "Reset my password\nUnlock my account\nChange my email",
        },
      },
    );
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    await waitFor(() =>
      expect(screen.getByTestId("utterance-total-rows")).toHaveTextContent("3"),
    );
    expect(await screen.findByText("Reset my password")).toBeInTheDocument();
    expect(screen.getByText("Unlock my account")).toBeInTheDocument();
    expect(screen.getByText("Change my email")).toBeInTheDocument();
  });

  it.each(["Add", "Ctrl+Enter"])(
    "enforces the 2000 limit and retains rejected input via %s",
    async (action) => {
      render(<CreateExpertAgentNew />);
      fillRequiredProfile();
      fireEvent.click(screen.getByRole("button", { name: "Next" }));
      await screen.findByRole("heading", { name: "Set utterances" });
      const input = screen.getByRole("textbox", { name: "Add utterances" });
      const entries = Array.from({ length: 2001 }, (_, i) => `Question ${i}`);
      const add = () => {
        if (action === "Add")
          fireEvent.click(screen.getByRole("button", { name: "Add" }));
        else fireEvent.keyDown(input, { key: "Enter", ctrlKey: true });
      };
      fireEvent.change(input, { target: { value: entries.join("\n") } });
      add();
      expect(input).toHaveValue(entries.join("\n"));
      expect(input).toHaveFocus();
      expect(input).toHaveAttribute("aria-invalid", "true");
      expect(input).toHaveAccessibleDescription(
        /Adding 2001 utterances would exceed the limit of 2000\. This coworker skill already has 0\./,
      );
      expect(screen.getByText("Utterances (0)")).toBeInTheDocument();
      fireEvent.change(input, {
        target: {
          value: [...entries.slice(0, 2000), " QUESTION 0 "].join("\n"),
        },
      });
      add();
      expect(screen.getByText("Utterances (2000)")).toBeInTheDocument();
      expect(input).toHaveValue("");
      expect(input).toHaveAttribute("aria-invalid", "false");
      fireEvent.change(input, { target: { value: "One more" } });
      add();
      expect(input).toHaveAttribute("aria-invalid", "true");
      expect(screen.getByText("Utterances (2000)")).toBeInTheDocument();
    },
  );

  it("rejects oversized AI results and avoids generation at the limit", async () => {
    const entries = Array.from({ length: 2001 }, (_, i) => `Question ${i}`);
    const generateUtterances = jest
      .fn()
      .mockResolvedValueOnce(entries)
      .mockResolvedValueOnce(entries.slice(0, 2000));
    mockUseGenerateUtterances.mockReturnValue({
      generateUtterances,
      isPending: false,
    });
    render(<CreateExpertAgentNew />);
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    fireEvent.click(screen.getByRole("link", { name: "Generate with AI" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "maximum of 2000 utterances",
    );
    expect(screen.getByText("Utterances (0)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Generate with AI" }));
    await screen.findByText("Utterances (2000)");
    fireEvent.click(screen.getByRole("link", { name: "Generate with AI" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "maximum of 2000 utterances",
    );
    expect(generateUtterances).toHaveBeenCalledTimes(2);
  });

  it("adds utterances with Shift, Cmd, or Ctrl plus Enter", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    const input = screen.getByPlaceholderText(
      "Type or paste utterances here. Separate multiple utterances with a new line",
    );
    fireEvent.change(input, {
      target: { value: "Reset my password\nUnlock my account" },
    });
    fireEvent.keyDown(input, { key: "Enter", shiftKey: true });

    expect(await screen.findByText("Reset my password")).toBeInTheDocument();
    expect(screen.getByText("Unlock my account")).toBeInTheDocument();
  });

  it("uses DataView for added utterances and removes a row from the workflow draft", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    fireEvent.change(
      screen.getByPlaceholderText(
        "Type or paste utterances here. Separate multiple utterances with a new line",
      ),
      { target: { value: "Reset my password\nUnlock my account" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(
      await screen.findByRole("region", { name: "Utterances table" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("checkbox", { name: "Select Reset my password" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("textbox", { name: "Search utterances" }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByTestId("utterance-total-rows")).toHaveTextContent("2"),
    );
    fireEvent.change(
      screen.getByRole("textbox", { name: "Search utterances" }),
      {
        target: { value: "unlock" },
      },
    );
    await waitFor(() =>
      expect(screen.queryByText("Reset my password")).not.toBeInTheDocument(),
    );
    await waitFor(() =>
      expect(screen.getByTestId("utterance-total-rows")).toHaveTextContent("1"),
    );
    expect(screen.getByText("Unlock my account")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByTestId("utterance-total-rows")).toHaveTextContent("1"),
    );
    fireEvent.doubleClick(screen.getByText("Unlock my account"));
    fireEvent.change(
      screen.getByRole("textbox", {
        name: "Edit utterance: Unlock my account",
      }),
      { target: { value: "Reset my password" } },
    );
    expect(
      screen.getByRole("textbox", {
        name: "Edit utterance: Unlock my account",
      }),
    ).toHaveFocus();
    expect(
      await screen.findByText(
        "This utterance already exists. Enter a unique utterance.",
      ),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save edit" }));
    expect(
      screen.getByRole("textbox", {
        name: "Edit utterance: Unlock my account",
      }),
    ).toBeInTheDocument();
    fireEvent.change(
      screen.getByRole("textbox", {
        name: "Edit utterance: Unlock my account",
      }),
      { target: { value: "Unlock my work account" } },
    );
    fireEvent.keyDown(
      screen.getByRole("textbox", {
        name: "Edit utterance: Unlock my account",
      }),
      { key: "Enter" },
    );
    expect(
      await screen.findByText("Unlock my work account"),
    ).toBeInTheDocument();
    expect(screen.queryByText("Unlock my account")).not.toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", {
        name: "Edit utterance: Unlock my work account",
      }),
    );
    fireEvent.change(
      screen.getByRole("textbox", {
        name: "Edit utterance: Unlock my work account",
      }),
      { target: { value: "Temporary edit" } },
    );
    fireEvent.keyDown(
      screen.getByRole("textbox", {
        name: "Edit utterance: Unlock my work account",
      }),
      { key: "Escape" },
    );
    expect(screen.getByText("Unlock my work account")).toBeInTheDocument();
    expect(screen.queryByText("Temporary edit")).not.toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Remove Unlock my work account" }),
    );

    fireEvent.change(
      screen.getByRole("textbox", { name: "Search utterances" }),
      {
        target: { value: "" },
      },
    );
    expect(await screen.findByText("Reset my password")).toBeInTheDocument();
    expect(screen.queryByText("Unlock my account")).not.toBeInTheDocument();
  });

  it("bulk deletes selected utterances", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    fireEvent.change(
      screen.getByPlaceholderText(
        "Type or paste utterances here. Separate multiple utterances with a new line",
      ),
      { target: { value: "Reset my password\nUnlock my account" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    await screen.findByRole("checkbox", {
      name: "Select Reset my password",
    });
    const deleteSelectedButton = screen.getByRole("button", {
      name: "Delete selected utterances",
    });
    expect(deleteSelectedButton).toBeDisabled();
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Select Reset my password" }),
    );
    expect(deleteSelectedButton).toBeEnabled();
    fireEvent.click(deleteSelectedButton);

    await waitFor(() =>
      expect(screen.queryByText("Reset my password")).not.toBeInTheDocument(),
    );
    expect(screen.getByText("Unlock my account")).toBeInTheDocument();
    const deletionStatus = screen
      .getAllByRole("status")
      .find((element) => element.getAttribute("data-severity") === "success");
    expect(deletionStatus).toHaveTextContent("1 utterance(s) deleted.");
    fireEvent.click(
      screen.getByRole("button", { name: "Dismiss deletion confirmation" }),
    );
    expect(
      screen.queryByText("1 utterance(s) deleted."),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Delete selected utterances" }),
    ).toBeDisabled();
  });

  it("disables row edit and delete actions when all utterances are selected", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    fireEvent.change(
      screen.getByPlaceholderText(
        "Type or paste utterances here. Separate multiple utterances with a new line",
      ),
      { target: { value: "Reset my password\nUnlock my account" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    await screen.findByRole("checkbox", { name: "Select Reset my password" });
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Select Reset my password" }),
    );
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Select Unlock my account" }),
    );

    expect(
      screen.getByRole("button", { name: "Delete selected utterances" }),
    ).toBeEnabled();
    expect(
      screen.getByRole("button", { name: "Edit utterance: Reset my password" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Remove Reset my password" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Edit utterance: Unlock my account" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Remove Unlock my account" }),
    ).toBeDisabled();
  });

  it("returns to the last available utterance page when deleting the last page", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    fireEvent.change(
      screen.getByPlaceholderText(
        "Type or paste utterances here. Separate multiple utterances with a new line",
      ),
      {
        target: {
          value: Array.from(
            { length: 12 },
            (_, index) => `Example utterance ${index + 1}`,
          ).join("\n"),
        },
      },
    );
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    await screen.findByText("Example utterance 1");
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    await screen.findByText("Example utterance 6");
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    await screen.findByText("Example utterance 11");

    fireEvent.click(
      screen.getByRole("checkbox", { name: "Select Example utterance 11" }),
    );
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Select Example utterance 12" }),
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Delete selected utterances" }),
    );

    expect(await screen.findByText("Example utterance 6")).toBeInTheDocument();
    expect(screen.getByText("Example utterance 10")).toBeInTheDocument();
    expect(screen.queryByText("Example utterance 11")).not.toBeInTheDocument();
  });

  it("disables Next until one utterance is added", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("enables Next and advances after ten utterances are added", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    fireEvent.change(
      screen.getByPlaceholderText(
        "Type or paste utterances here. Separate multiple utterances with a new line",
      ),
      {
        target: {
          value: Array.from(
            { length: 10 },
            (_, index) => `Example utterance ${index + 1}`,
          ).join("\n"),
        },
      },
    );
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByRole("heading", {
        name: "Choose MCP tool (optional)",
      }),
    ).toBeInTheDocument();
  });

  it("adds unique AI-generated utterances through the API facade", async () => {
    const generateUtterances = jest
      .fn()
      .mockResolvedValue(["Reset my password", "Unlock my account"]);
    mockUseGenerateUtterances.mockReturnValue({
      generateUtterances,
      isPending: false,
    });
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    const generateLink = screen.getByRole("link", { name: "Generate with AI" });
    expect(screen.getByRole("textbox", { name: "Add utterances" })).toHaveStyle(
      {
        display: "block",
      },
    );
    expect(generateLink.firstElementChild?.querySelector("svg")).toHaveClass(
      "lucide-sparkle",
    );
    fireEvent.click(generateLink);

    await waitFor(() =>
      expect(generateUtterances).toHaveBeenCalledWith({
        existing_utterances: [],
        skill_description: "Answers legal compliance questions.",
        skill_name: "legal-compliance-advisor",
      }),
    );
    await waitFor(() =>
      expect(screen.getByTestId("utterance-total-rows")).toHaveTextContent("2"),
    );
  });

  it("shows an utterance-section overlay while AI generates utterances", async () => {
    mockUseGenerateUtterances.mockReturnValue({
      generateUtterances: jest.fn(),
      isPending: true,
    });
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(
      await screen.findByTestId("set-utterances-loading"),
    ).toBeInTheDocument();
    const utterancesStep = screen.getByTestId("set-utterances-step");
    expect(utterancesStep.querySelector(".lucide-sparkle")).toBeInTheDocument();
    expect(
      within(screen.getByTestId("set-utterances-loading")).getByText(
        "Generating utterances...",
      ),
    ).toBeInTheDocument();
    expect(utterancesStep).toHaveAttribute("aria-busy", "true");
  });

  it("reports when AI generates no new utterances", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Set utterances" });
    fireEvent.click(screen.getByRole("link", { name: "Generate with AI" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveAttribute("data-severity", "error");
    expect(alert).toHaveTextContent(
      "No new utterances were generated. Add more coworker skill details and try again.",
    );
  });

  it("retains required and optional draft values after navigating between steps", async () => {
    render(<CreateExpertAgentNew />);

    await waitFor(() => expect(mockUseListCategories).toHaveBeenCalledTimes(1));
    fillRequiredProfile({
      description: "Provides legal compliance guidance.",
      skillName: "legal-advisor",
    });
    fireEvent.change(screen.getByLabelText("System instruction"), {
      target: { value: "Give accurate compliance guidance." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    await screen.findByRole("heading", { name: "Set utterances" });
    fireEvent.click(
      screen.getByRole("button", { name: "Add coworker skill profile" }),
    );

    expect(screen.getByLabelText("Coworker skill name")).toHaveValue(
      "legal-advisor",
    );
    expect(screen.getByLabelText("Description")).toHaveValue(
      "Provides legal compliance guidance.",
    );
    expect(screen.getByLabelText("Coworker")).toHaveValue("legal");
    expect(screen.getByLabelText("System instruction")).toHaveValue(
      "Give accurate compliance guidance.",
    );
  });
});
