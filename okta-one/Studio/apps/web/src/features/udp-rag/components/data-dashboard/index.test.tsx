import React from "react";
import {
  fireEvent,
  render as rtlRender,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { ListingPageTemplate } from "@/components/common/listing";
import { apiClient } from "@/lib/apiClient";
import { trackPendoEvent } from "@/lib/pendo";
import { UDP_RAG_ADMIN_GROUP } from "@/lib/rag-groups";
import { useCapabilityContext } from "@/providers/Capability";
import { DataDashboard } from ".";

// DataDashboard uses useQueryClient(), which requires a QueryClientProvider
// ancestor. Wrap every render with a fresh client so query state never leaks
// between tests.
function render(...args: Parameters<typeof rtlRender>) {
  const queryClient = new QueryClient();
  const [ui, options] = args;
  return rtlRender(
    <QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>,
    options,
  );
}

// Expected output of the shared Studio formatter (`@/lib/format-date-time`): mm/dd/yyyy,
// hh:mm AM/PM in UTC, so these strings do not depend on the runner's timezone.
const EXPECTED_DATES: Record<string, string> = {
  "2025-12-31T12:00:00Z": "12/31/2025, 12:00 PM",
  "2026-01-01T12:00:00Z": "01/01/2026, 12:00 PM",
  "2026-01-02T12:00:00Z": "01/02/2026, 12:00 PM",
  "2026-01-03T12:00:00Z": "01/03/2026, 12:00 PM",
  "2026-01-04T12:00:00Z": "01/04/2026, 12:00 PM",
};

function formatExpectedDate(value: string) {
  const expected = EXPECTED_DATES[value];
  if (!expected) throw new Error(`Add an expected date string for ${value}`);
  return expected;
}

const mockPush = jest.fn();
const mockReplace = jest.fn();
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
  usePathname: () => "/udp-rag",
  useRouter: () => ({ push: mockPush, replace: mockReplace }),
  useSearchParams: () => mockSearchParams,
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

let mockPermissions: string[] = [];

jest.mock("@/providers/Auth", () => ({
  useAuthContext: () => ({
    permissions: mockPermissions,
    user: { email: "test@example.com", id: "user-1" },
  }),
}));

jest.mock("@/lib/pendo", () => ({ trackPendoEvent: jest.fn() }));

jest.mock("@/lib/apiClient", () => ({
  TransitionStatus: jest.requireActual("@/lib/generated/studio/model")
    .TransitionStatus,
  apiClient: {
    rag: {
      useListCollections: jest.fn(),
      useListConnectors: jest.fn(() => ({ data: [] })),
      useListConsumerBindings: jest.fn(),
      useListDataSources: jest.fn(),
      useTransitionDataSource: jest.fn(),
      useTransitionCollection: jest.fn(),
    },
  },
}));

jest.mock("@/components/common/details-drawer", () => ({
  ResourceDetailsDrawer: jest.fn(
    ({
      isOpen,
      primaryAction,
      renderDetails,
      secondaryAction,
      source,
      title,
    }: any) =>
      isOpen ? (
        <aside role="dialog">
          <h2>
            {typeof title === "function" ? title({ data: source.data }) : title}
          </h2>
          {source.data
            ? renderDetails(source.data, { data: source.data })
            : null}
          {secondaryAction ? (
            <button
              disabled={secondaryAction.isDisabled}
              onClick={secondaryAction.onClick}
            >
              {secondaryAction.label}
            </button>
          ) : null}
          {primaryAction ? (
            <button
              disabled={primaryAction.isDisabled}
              onClick={primaryAction.onClick}
            >
              {primaryAction.label}
            </button>
          ) : null}
        </aside>
      ) : null,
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
  ListingPageTemplate: jest.fn((props) => (
    <section data-testid="listing-template">
      <h1>{props.title}</h1>
      {props.tabs.map((tab: any) => {
        const result = tab.source.useList(tab.source.options);
        const rows = result.data ? tab.source.selectRows(result.data) : [];

        return (
          <div key={tab.id}>
            <span>{tab.label}</span>
            {rows.map((row: any) => (
              <article
                data-testid={`row-${tab.id}-${row.id}`}
                key={row.id}
              >
                {tab.columns.map((column: any) => (
                  <div
                    data-testid={`cell-${tab.id}-${row.id}-${column.id}`}
                    key={column.id}
                  >
                    {column.renderCell
                      ? column.renderCell(row)
                      : String(column.accessor?.(row) ?? "")}
                  </div>
                ))}
              </article>
            ))}
          </div>
        );
      })}
    </section>
  )),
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
      ...props
    }: any) => <Component {...props}>{children}</Component>,
    Button: ({ isDisabled, label, onClick }: any) => (
      <button
        disabled={isDisabled}
        onClick={onClick}
      >
        {label}
      </button>
    ),
    Callout: ({ children, role, text, title }: any) => (
      <div role={role}>
        {title}
        {text}
        {children}
      </div>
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
    Link: ({ ariaLabel, children, href, onClick }: any) => (
      <a
        aria-label={ariaLabel}
        href={href}
        onClick={onClick}
      >
        {children}
      </a>
    ),
    MenuButton: ({ ariaLabel, children }: any) => (
      <div
        aria-label={ariaLabel}
        role="group"
      >
        {children}
      </div>
    ),
    MenuItem: ({ children, isDisabled, onClick }: any) => (
      <button
        disabled={isDisabled}
        onClick={onClick}
      >
        {children}
      </button>
    ),
    Paragraph: ({ children }: any) => <p>{children}</p>,
    Status: ({ label }: any) => <span>{label}</span>,
    Support: ({ children }: any) => <span>{children}</span>,
    Tag: ({ label }: any) => <span>{label}</span>,
    TextField: ({ isDisabled, label, onChange, placeholder, value }: any) => (
      <label>
        {label}
        <textarea
          disabled={isDisabled}
          onChange={onChange}
          placeholder={placeholder}
          value={value}
        />
      </label>
    ),
    odysseyTranslate,
  };
});

const mockUseCapabilityContext = useCapabilityContext as jest.MockedFunction<
  typeof useCapabilityContext
>;
const mockListingPageTemplate = ListingPageTemplate as jest.Mock;
const mockUseListDataSources = apiClient.rag.useListDataSources as jest.Mock;
const mockUseListCollections = apiClient.rag.useListCollections as jest.Mock;
const mockUseListConsumerBindings = apiClient.rag
  .useListConsumerBindings as jest.Mock;
const mockUseTransitionDataSource = apiClient.rag
  .useTransitionDataSource as jest.Mock;
const mockUseTransitionCollection = apiClient.rag
  .useTransitionCollection as jest.Mock;

const dataSources = [
  {
    agent_count: 2,
    collection_ids: ["collection-1"],
    chunking_strategy: "smart",
    classification: "INTERNAL",
    connector_type: "google_drive",
    connector_values: { folderIds: "folder-123" },
    created_at: "2025-12-31T12:00:00Z",
    created_by: "creator@example.com",
    description: "Human resources drive content",
    exclusion_filters: ["*.png"],
    id: "source-1",
    last_synced_at: "2026-01-01T12:00:00Z",
    name: "HR Drive",
    owners: ["owner@example.com", "backup@example.com"],
    pii_handling: "redact",
    status: "active",
    tags: ["hr"],
    total_documents: 42,
    updated_by: "editor@example.com",
  },
];

const collections = [
  {
    activated_at: "2026-01-04T12:00:00Z",
    approved_at: "2026-01-03T12:00:00Z",
    approved_by: "approver@example.com",
    created_at: "2026-01-01T12:00:00Z",
    created_by: "collection-creator@example.com",
    data_source_ids: ["source-1"],
    description: "HR knowledge collection",
    id: "collection-1",
    name: "HR Collection",
    owners: ["collection-owner@example.com"],
    status: "ready",
    tags: ["hr", "policy"],
    updated_at: "2026-01-02T12:00:00Z",
    updated_by: "collection-editor@example.com",
    version: 1,
  },
];

const bindings = [
  {
    collection_id: "collection-1",
    consumer_kind: "skill",
    consumer_name: "Benefits Agent",
  },
];

describe("DataDashboard", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockSearchParams = new URLSearchParams();
    mockUseCapabilityContext.mockReturnValue({
      access: null,
      error: null,
      hasOwnership: jest.fn(),
      isLoading: false,
      isSuperAdmin: false,
      owns: (_entityType: string, entityId: string) => entityId === "source-1",
      refresh: jest.fn(),
    } as any);
    mockUseListDataSources.mockReturnValue({
      data: dataSources,
      isLoading: false,
    });
    mockUseListCollections.mockReturnValue({
      data: collections,
      isLoading: false,
    });
    mockUseListConsumerBindings.mockReturnValue({
      data: bindings,
      isLoading: false,
    });
    mockUseTransitionDataSource.mockReturnValue({
      transitionDataSource: jest.fn(),
      isPending: false,
    });
    mockUseTransitionCollection.mockReturnValue({
      transitionCollection: jest.fn(),
      isPending: false,
    });
  });

  it("shows a saved confirmation whose name opens the details drawer", () => {
    mockSearchParams = new URLSearchParams({
      "datasource-name": "HR Drive",
      "datasource-id": "source-1",
    });
    render(<DataDashboard />);

    const lastProps = mockListingPageTemplate.mock.calls.at(-1)?.[0];
    render(<>{lastProps?.notice}</>);

    const notice = screen.getByTestId("data-source-saved-notice");
    expect(notice).toHaveTextContent(
      'A data source, "HR Drive", has been successfully saved.',
    );
    expect(
      within(notice).getByRole("button", {
        name: "Dismiss saved data source notice",
      }),
    ).toBeInTheDocument();

    fireEvent.click(within(notice).getByRole("link", { name: '"HR Drive"' }));
    const drawer = within(screen.getByRole("dialog"));
    expect(
      drawer.getByText("Human resources drive content"),
    ).toBeInTheDocument();
    // Both one-time parameters are stripped so a reload does not repeat it.
    expect(mockReplace).toHaveBeenCalledWith("/udp-rag");
  });

  it("shows the saved name as plain text until its row is in the listing", () => {
    mockSearchParams = new URLSearchParams({
      "datasource-name": "2026 data source",
      "datasource-id": "not-loaded-yet",
    });
    render(<DataDashboard />);

    const lastProps = mockListingPageTemplate.mock.calls.at(-1)?.[0];
    render(<>{lastProps?.notice}</>);

    const notice = screen.getByTestId("data-source-saved-notice");
    expect(notice).toHaveTextContent('"2026 data source"');
    expect(within(notice).queryByRole("link")).toBeNull();
  });

  it("selects the Collections tab from the tab query parameter", () => {
    mockSearchParams = new URLSearchParams({ tab: "collections" });
    render(<DataDashboard />);

    const lastProps = mockListingPageTemplate.mock.calls.at(-1)?.[0];
    expect(lastProps?.tabQueryParam).toBe("tab");
  });

  it("shows no created notice without a datasource-name parameter", () => {
    render(<DataDashboard />);

    const { notice } = mockListingPageTemplate.mock.calls[0][0];
    expect(notice).toBeUndefined();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("configures ListingPageTemplate with Data Sources and Collections tabs", () => {
    render(<DataDashboard />);

    expect(
      screen.getByRole("heading", { name: "Unstructured Data" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Data Sources")).toBeInTheDocument();
    expect(screen.getByText("Collections")).toBeInTheDocument();
    expect(mockListingPageTemplate).toHaveBeenCalledWith(
      expect.objectContaining({
        description:
          "Manage data sources, collections, and RAG indexing pipeline",
        isFullWidth: true,
        primaryAction: expect.objectContaining({ label: "Add data source" }),
        secondaryActions: [
          expect.objectContaining({ label: "Create collection" }),
        ],
        tabs: expect.any(Array),
        title: "Unstructured Data",
      }),
      undefined,
    );
  });

  it("invalidates the RAG queries when a collection-name param signals a save", () => {
    const invalidate = jest.spyOn(QueryClient.prototype, "invalidateQueries");
    mockSearchParams = new URLSearchParams({
      "collection-name": "test collection",
      tab: "collections",
    });
    render(<DataDashboard />);

    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["studio", "rag"] });
    invalidate.mockRestore();
  });

  it("does not invalidate the RAG queries on load without a collection-name param", () => {
    const invalidate = jest.spyOn(QueryClient.prototype, "invalidateQueries");
    render(<DataDashboard />);

    expect(invalidate).not.toHaveBeenCalled();
    invalidate.mockRestore();
  });

  it("does not show a saved-collection notice without a collection-name query param", () => {
    render(<DataDashboard />);

    expect(mockListingPageTemplate.mock.calls[0][0].notice).toBeUndefined();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("shows a dismissible success notice for a created collection and strips the query param", () => {
    mockSearchParams = new URLSearchParams({
      "collection-name": "test collection",
      tab: "collections",
    });
    render(<DataDashboard />);

    const { notice } = mockListingPageTemplate.mock.calls.at(-1)![0];
    render(<>{notice}</>);

    const savedNotice = screen.getByTestId("collection-saved-notice");
    expect(savedNotice).toHaveTextContent(
      'A collection "test collection" has been successfully saved.',
    );
    expect(
      within(savedNotice).getByRole("button", {
        name: "Dismiss saved collection notice",
      }),
    ).toBeInTheDocument();
    expect(mockReplace).toHaveBeenCalledWith("/udp-rag?tab=collections");
  });

  it("uses the supported RAG listing columns only", () => {
    render(<DataDashboard />);

    const [dataSourceTab, collectionTab] =
      mockListingPageTemplate.mock.calls[0][0].tabs;

    expect(dataSourceTab.columns.map((column: any) => column.id)).toEqual([
      "name",
      "status",
      "description",
      "contentStatus",
      "owner",
      "updatedAt",
      "lastSyncedAt",
      "source",
      "actions",
    ]);
    expect(collectionTab.columns.map((column: any) => column.id)).toEqual([
      "name",
      "status",
      "description",
      "dataSourceCount",
      "owner",
      "updatedAt",
      "actions",
    ]);
    expect(dataSourceTab.columns[0].header).toBe("Data sources");
    expect(collectionTab.columns[0].header).toBe("Collections");
  });

  it("shows a dash for empty descriptions and matches the agent description width", () => {
    render(<DataDashboard />);

    const [dataSourceTab] = mockListingPageTemplate.mock.calls[0][0].tabs;
    const descriptionColumn = dataSourceTab.columns.find(
      (column: { id: string }) => column.id === "description",
    );

    render(<>{descriptionColumn.renderCell({ description: "   " })}</>);

    expect(screen.getByText("-")).toBeInTheDocument();
    expect(descriptionColumn.grow).toBe(1);
    expect(descriptionColumn.minSize).toBe(220);
    expect(descriptionColumn.maxSize).toBe(300);
  });

  it("uses sentence-case sort labels in both tabs without changing headings", () => {
    render(<DataDashboard />);

    const { tabs } = mockListingPageTemplate.mock.calls[0][0];
    const headersByTab = [
      [
        ["Data sources", "data sources"],
        ["Status", "status"],
        ["Description", "description"],
        ["Content status", undefined],
        ["Owners", "owners"],
        ["Last updated", "last updated"],
        ["Last sync time", "last sync time"],
        ["Source", "source"],
        ["", undefined],
      ],
      [
        ["Collections", "collections"],
        ["Status", "status"],
        ["Description", "description"],
        ["Data sources", "no. of data sources"],
        ["Owners", "owners"],
        ["Last updated", "last updated"],
        ["", undefined],
      ],
    ];
    headersByTab.forEach((expected, index) => {
      expect(
        tabs[index].columns.map(
          (column: { header: string; sortLabel?: string }) => [
            column.header,
            column.sortLabel,
          ],
        ),
      ).toEqual(expected);
    });
  });

  it("shows the total document count, linked to the documents page", () => {
    render(<DataDashboard />);

    const [dataSourceTab] = mockListingPageTemplate.mock.calls[0][0].tabs;
    const contentColumn = dataSourceTab.columns.find(
      (column: { id: string }) => column.id === "contentStatus",
    );

    const { container: withDocuments } = render(
      <>{contentColumn.renderCell({ id: "ds-1", documentCount: 1234 })}</>,
    );
    expect(
      within(withDocuments).getByRole("link", { name: "1,234" }),
    ).toHaveAttribute("href", "/udp-rag/sources/ds-1/documents");

    const { container: withoutDocuments } = render(
      <>{contentColumn.renderCell({ id: "ds-2", documentCount: 0 })}</>,
    );
    expect(within(withoutDocuments).queryByRole("link")).toBeNull();
    expect(within(withoutDocuments).getByText("-")).toBeInTheDocument();
  });

  it("maps API data source rows for the listing template", () => {
    render(<DataDashboard />);

    const dataSourceTab = mockListingPageTemplate.mock.calls[0][0].tabs[0];
    const rows = dataSourceTab.source.selectRows({
      bindings,
      collections,
      dataSources,
    });

    expect(rows).toEqual([
      expect.objectContaining({
        agentCount: 2,
        collectionName: "HR Collection",
        documentCount: 42,
        id: "source-1",
        kind: "data-source",
        name: "HR Drive",
        owner: "owner@example.com",
        owners: ["owner@example.com", "backup@example.com"],
        sourceType: "Google Drive",
        status: "active",
      }),
    ]);
  });

  it("maps API collection rows and counts bound agents", () => {
    render(<DataDashboard />);

    const collectionTab = mockListingPageTemplate.mock.calls[0][0].tabs[1];
    const rows = collectionTab.source.selectRows({
      bindings,
      collections,
      dataSources,
    });

    expect(rows).toEqual([
      expect.objectContaining({
        agentCount: 1,
        createdBy: "collection-creator@example.com",
        dataSourceCount: 1,
        dataSourceNames: [
          expect.objectContaining({ id: "source-1", name: "HR Drive" }),
        ],
        id: "collection-1",
        kind: "collection",
        name: "HR Collection",
        owner: "collection-owner@example.com",
        skillNames: ["Benefits Agent"],
        status: "ready",
        tags: ["hr", "policy"],
        updatedBy: "collection-editor@example.com",
        version: 1,
      }),
    ]);
  });

  it("shows table tooltips for descriptions and multi-owner cells", async () => {
    const user = userEvent.setup();

    render(<DataDashboard />);

    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    const dataSourceDescriptionCell = screen.getByText(
      "Human resources drive content",
    );
    await user.hover(dataSourceDescriptionCell);
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Human resources drive content",
    );
    await user.unhover(dataSourceDescriptionCell);

    const multiOwnerCell = screen.getByText("+1").parentElement as HTMLElement;
    expect(multiOwnerCell).toHaveTextContent("Owner +1");
    await user.hover(multiOwnerCell);
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Owner, Backup",
    );
    await user.unhover(multiOwnerCell);

    const collectionDescriptionCell = screen.getByText(
      "HR knowledge collection",
    );
    await user.hover(collectionDescriptionCell);
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "HR knowledge collection",
    );
    await user.unhover(collectionDescriptionCell);

    await user.hover(screen.getByText("Collection Owner"));
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("applies RBAC ownership filters for data sources", () => {
    render(<DataDashboard />);

    const dataSourceTab = mockListingPageTemplate.mock.calls[0][0].tabs[0];
    const rows = dataSourceTab.source.selectRows({
      bindings,
      collections,
      dataSources,
    });
    const ownershipFilter = dataSourceTab
      .filters(rows)
      .find((filter: any) => filter.id === "dataSourceOwnership");

    expect(ownershipFilter.value).toBeUndefined();
    expect(ownershipFilter.options).toEqual([
      { label: "My Data Sources", value: "mine" },
    ]);
    expect(ownershipFilter.matcher(rows[0], "mine")).toBe(true);
    expect(ownershipFilter.matcher({ ...rows[0], id: "other" }, "mine")).toBe(
      false,
    );
  });

  it("limits Mine to owned rows even for super admins", () => {
    mockUseCapabilityContext.mockReturnValue({
      access: null,
      error: null,
      hasOwnership: jest.fn(),
      isLoading: false,
      isSuperAdmin: true,
      owns: (_entityType: string, entityId: string) => entityId === "source-1",
      refresh: jest.fn(),
    } as any);

    render(<DataDashboard />);

    const dataSourceTab = mockListingPageTemplate.mock.calls[0][0].tabs[0];
    const rows = dataSourceTab.source.selectRows({
      bindings,
      collections,
      dataSources,
    });
    const ownershipFilter = dataSourceTab
      .filters(rows)
      .find((filter: any) => filter.id === "dataSourceOwnership");

    expect(ownershipFilter.matcher(rows[0], "mine")).toBe(true);
    expect(ownershipFilter.matcher({ ...rows[0], id: "other" }, "mine")).toBe(
      false,
    );
  });

  it("opens the common details drawer when a data source name is clicked", () => {
    render(<DataDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "HR Drive" }));

    const drawer = within(screen.getByRole("dialog"));

    expect(drawer.getByText("HR Drive")).toBeInTheDocument();
    expect(drawer.getByText("Description")).toBeInTheDocument();
    expect(
      drawer.getByText("Human resources drive content"),
    ).toBeInTheDocument();
    expect(drawer.getByText("Status")).toBeInTheDocument();
    expect(drawer.getByText("ACTIVE")).toBeInTheDocument();
    expect(drawer.getByText("Source type")).toBeInTheDocument();
    expect(drawer.getByText("Google Drive")).toBeInTheDocument();
    expect(drawer.getByText("Classification")).toBeInTheDocument();
    expect(drawer.getByText("INTERNAL")).toBeInTheDocument();
    expect(drawer.getByText("PII handling")).toBeInTheDocument();
    expect(drawer.getByText("redact")).toBeInTheDocument();
    expect(drawer.getByText("Chunking")).toBeInTheDocument();
    expect(drawer.getByText("smart")).toBeInTheDocument();
    expect(
      drawer.getByText("owner@example.com, backup@example.com"),
    ).toBeInTheDocument();
    expect(drawer.getByText("Connector values")).toBeInTheDocument();
    expect(drawer.getByText("folderIds")).toBeInTheDocument();
    expect(drawer.getByText("folder-123")).toBeInTheDocument();
    expect(drawer.getByText("Exclusion filters")).toBeInTheDocument();
    expect(drawer.getByText("*.png")).toBeInTheDocument();
  });

  describe("data source review", () => {
    const transitionDataSource = jest.fn().mockResolvedValue({});

    beforeEach(() => {
      mockPermissions = [UDP_RAG_ADMIN_GROUP];
      mockUseCapabilityContext.mockReturnValue({
        access: null,
        error: null,
        hasOwnership: jest.fn(),
        isLoading: false,
        isSuperAdmin: true,
        owns: () => false,
        refresh: jest.fn(),
      } as any);
      mockUseListDataSources.mockReturnValue({
        data: [{ ...dataSources[0], status: "pending_review" }],
        isLoading: false,
      });
      mockUseTransitionDataSource.mockReturnValue({
        transitionDataSource,
        isPending: false,
      });
    });

    afterEach(() => {
      mockPermissions = [];
    });

    it("tracks an approval", async () => {
      render(<DataDashboard />);

      fireEvent.click(
        within(screen.getByTestId("row-data-sources-source-1")).getByRole(
          "button",
          { name: "Approve" },
        ),
      );

      await waitFor(() =>
        expect(trackPendoEvent).toHaveBeenCalledWith(
          "data_source_status_changed",
          expect.objectContaining({
            object_id: "source-1",
            object_type: "data_source",
            previous_status: "pending_review",
            new_status: "approved",
          }),
        ),
      );
    });

    it("tracks a rejection", async () => {
      const user = userEvent.setup();
      render(<DataDashboard />);

      await user.click(
        within(screen.getByTestId("row-data-sources-source-1")).getByRole(
          "button",
          { name: "Reject" },
        ),
      );
      const dialog = within(screen.getByRole("dialog"));
      await user.type(dialog.getByRole("textbox"), "Out of scope");
      await user.click(
        dialog.getByRole("button", { name: "Reject data source" }),
      );

      await waitFor(() =>
        expect(trackPendoEvent).toHaveBeenCalledWith(
          "data_source_status_changed",
          expect.objectContaining({
            object_id: "source-1",
            previous_status: "pending_review",
            new_status: "rejected",
          }),
        ),
      );
    });

    it("does not track a failed approval", async () => {
      transitionDataSource.mockRejectedValueOnce(new Error("nope"));
      render(<DataDashboard />);

      fireEvent.click(
        within(screen.getByTestId("row-data-sources-source-1")).getByRole(
          "button",
          { name: "Approve" },
        ),
      );

      await waitFor(() => expect(transitionDataSource).toHaveBeenCalled());
      expect(trackPendoEvent).not.toHaveBeenCalled();
    });
  });

  it("lets super admins edit draft and rejected sources without an owner grant", () => {
    mockUseCapabilityContext.mockReturnValue({
      access: null,
      error: null,
      hasOwnership: jest.fn(),
      isLoading: false,
      isSuperAdmin: true,
      owns: () => false,
      refresh: jest.fn(),
    } as any);
    mockUseListDataSources.mockReturnValue({
      data: [
        { ...dataSources[0], id: "source-1", status: "draft" },
        { ...dataSources[0], id: "source-2", status: "rejected" },
        { ...dataSources[0], id: "source-3", status: "pending_review" },
        { ...dataSources[0], id: "source-4", status: "active" },
      ],
      isLoading: false,
    });

    render(<DataDashboard />);

    const editEnabled = (id: string) =>
      !within(screen.getByTestId(`row-data-sources-${id}`))
        .getByRole("button", { name: "Edit" })
        .hasAttribute("disabled");

    expect(editEnabled("source-1")).toBe(true);
    expect(editEnabled("source-2")).toBe(true);
    expect(editEnabled("source-3")).toBe(false);
    expect(editEnabled("source-4")).toBe(false);
  });

  it("only enables Edit for draft and failed data sources", () => {
    const ownedSource = (id: string, status: string) => ({
      ...dataSources[0],
      id,
      name: `Source ${status}`,
      status,
    });
    mockUseListDataSources.mockReturnValue({
      data: [
        ownedSource("source-1", "draft"),
        ownedSource("source-2", "rejected"),
        ownedSource("source-3", "pending_review"),
        ownedSource("source-4", "active"),
      ],
      isLoading: false,
    });
    mockUseCapabilityContext.mockReturnValue({
      access: null,
      error: null,
      hasOwnership: jest.fn(),
      isLoading: false,
      isSuperAdmin: false,
      owns: () => true,
      refresh: jest.fn(),
    } as any);

    render(<DataDashboard />);

    const editEnabled = (id: string) =>
      !within(screen.getByTestId(`row-data-sources-${id}`))
        .getByRole("button", { name: "Edit" })
        .hasAttribute("disabled");

    expect(editEnabled("source-1")).toBe(true);
    expect(editEnabled("source-2")).toBe(true);
    expect(editEnabled("source-3")).toBe(false);
    expect(editEnabled("source-4")).toBe(false);
  });

  it("only enables Edit for draft collections", () => {
    const collectionWithStatus = (id: string, status: string) => ({
      ...collections[0],
      id,
      name: `Collection ${status}`,
      status,
    });
    mockUseListCollections.mockReturnValue({
      data: [
        collectionWithStatus("collection-1", "draft"),
        collectionWithStatus("collection-2", "rejected"),
        collectionWithStatus("collection-3", "pending_review"),
        collectionWithStatus("collection-4", "active"),
      ],
      isLoading: false,
    });
    mockUseCapabilityContext.mockReturnValue({
      access: null,
      error: null,
      hasOwnership: jest.fn(),
      isLoading: false,
      isSuperAdmin: false,
      owns: () => true,
      refresh: jest.fn(),
    } as any);

    render(<DataDashboard />);

    const editEnabled = (id: string) =>
      !within(screen.getByTestId(`row-collections-${id}`))
        .getByRole("button", { name: "Edit" })
        .hasAttribute("disabled");

    expect(editEnabled("collection-1")).toBe(true);
    expect(editEnabled("collection-2")).toBe(false);
    expect(editEnabled("collection-3")).toBe(false);
    expect(editEnabled("collection-4")).toBe(false);
  });

  it.each([
    ["draft", true],
    ["rejected", false],
    ["pending_review", false],
    ["active", false],
  ])(
    "lets a super admin edit an unowned collection row only when it is a draft (%s: %s)",
    (status, expectedEnabled) => {
      mockUseListCollections.mockReturnValue({
        data: [{ ...collections[0], status }],
        isLoading: false,
      });
      mockUseCapabilityContext.mockReturnValue({
        access: null,
        error: null,
        hasOwnership: jest.fn(),
        isLoading: false,
        isSuperAdmin: true,
        owns: () => false,
        refresh: jest.fn(),
      } as any);

      render(<DataDashboard />);

      const rowEdit = within(
        screen.getByTestId("row-collections-collection-1"),
      ).getByRole("button", { name: "Edit" });
      expect(rowEdit.hasAttribute("disabled")).toBe(!expectedEnabled);
    },
  );

  it("renders each row's action menu in the pinned actions column", () => {
    render(<DataDashboard />);

    const dataSourceActions = within(
      screen.getByTestId("cell-data-sources-source-1-actions"),
    );
    const collectionActions = within(
      screen.getByTestId("cell-collections-collection-1-actions"),
    );

    expect(
      dataSourceActions.getByRole("group", { name: "Actions for HR Drive" }),
    ).toBeInTheDocument();
    expect(
      dataSourceActions.getByRole("button", { name: "Edit" }),
    ).toBeInTheDocument();
    expect(
      collectionActions.getByRole("group", {
        name: "Actions for HR Collection",
      }),
    ).toBeInTheDocument();
    expect(
      collectionActions.getByRole("button", { name: "Edit" }),
    ).toBeInTheDocument();

    // Odyssey's own row-actions column is not pinned, so the menus must not
    // be routed through it.
    const { tabs } = mockListingPageTemplate.mock.calls.at(-1)![0];
    expect(
      tabs.every(
        (tab: { rowActionMenuItems?: unknown }) => !tab.rowActionMenuItems,
      ),
    ).toBe(true);
  });

  it("opens the data source drawer from the row action menu", () => {
    render(<DataDashboard />);

    const dataSourceRow = within(
      screen.getByTestId("row-data-sources-source-1"),
    );
    const collectionRow = within(
      screen.getByTestId("row-collections-collection-1"),
    );

    expect(screen.queryByText("View documents")).not.toBeInTheDocument();
    expect(
      dataSourceRow.getByRole("button", { name: "View" }),
    ).toBeInTheDocument();
    expect(
      dataSourceRow.getByRole("button", { name: "Edit" }),
    ).toBeInTheDocument();
    expect(
      collectionRow.queryByRole("button", { name: "View" }),
    ).not.toBeInTheDocument();
    expect(collectionRow.getAllByRole("button")).toHaveLength(1);
    expect(
      collectionRow.getByRole("button", { name: "Edit" }),
    ).toBeInTheDocument();

    fireEvent.click(dataSourceRow.getByRole("button", { name: "View" }));

    const drawer = within(screen.getByRole("dialog"));

    expect(drawer.getByText("HR Drive")).toBeInTheDocument();
    expect(
      drawer.getByText("Human resources drive content"),
    ).toBeInTheDocument();
    expect(mockPush).not.toHaveBeenCalledWith(
      "/udp-rag/sources/source-1/documents",
    );
  });

  it("navigates to the data source editor from the drawer primary action", () => {
    mockUseListDataSources.mockReturnValue({
      data: [{ ...dataSources[0], status: "draft" }],
      isLoading: false,
    });
    render(<DataDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "HR Drive" }));
    fireEvent.click(screen.getByRole("button", { name: "Edit data source" }));

    expect(mockPush).toHaveBeenCalledWith(
      "/udp-rag/sources/source-1/edit?returnTo=%2Fudp-rag",
    );
  });

  it("disables the drawer edit action for an active data source", () => {
    render(<DataDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "HR Drive" }));
    const editButton = screen.getByRole("button", { name: "Edit data source" });

    expect(editButton).toBeDisabled();
    fireEvent.click(editButton);
    expect(mockPush).not.toHaveBeenCalledWith("/udp-rag/sources/source-1/edit");
  });

  it("opens the collection drawer with the simplified fields and a data sources table", () => {
    render(<DataDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "HR Collection" }));

    const drawer = within(screen.getByRole("dialog"));

    expect(drawer.getByText("HR Collection")).toBeInTheDocument();
    expect(drawer.getByText("HR knowledge collection")).toBeInTheDocument();
    // "Owner" / "Last updated" also head columns of the data sources table, so
    // check the field list (definition terms) separately from the table.
    const fieldLabels = drawer
      .getAllByRole("term")
      .map((term) => term.textContent);
    expect(fieldLabels).toEqual([
      "Description",
      "Status",
      "Owner",
      "Last updated",
    ]);
    expect(
      drawer.getByText("collection-owner@example.com"),
    ).toBeInTheDocument();
    expect(
      drawer.getByText(formatExpectedDate(collections[0].updated_at)),
    ).toBeInTheDocument();
    expect(drawer.getByText("Data Sources (1)")).toBeInTheDocument();
    [
      "Version",
      "Skills",
      "Tags",
      "Created by",
      "Updated by",
      "Approved by",
    ].forEach((label) =>
      expect(drawer.queryByText(label)).not.toBeInTheDocument(),
    );
  });

  it("shows each data source as an accordion with its details", () => {
    mockUseListCollections.mockReturnValue({
      data: [{ ...collections[0], data_source_ids: ["source-1", "source-2"] }],
      isLoading: false,
    });
    mockUseListDataSources.mockReturnValue({
      data: [
        ...dataSources,
        {
          ...dataSources[0],
          classification: "CONFIDENTIAL",
          connector_type: "sharepoint_online",
          connector_values: { siteUrl: "https://example.sharepoint.com" },
          id: "source-2",
          name: "Finance Share",
          pii_handling: "allow",
        },
      ],
      isLoading: false,
    });
    render(<DataDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "HR Collection" }));

    const drawer = within(screen.getByRole("dialog"));
    expect(drawer.getByText("Data Sources (2)")).toBeInTheDocument();
    expect(drawer.queryByRole("table")).not.toBeInTheDocument();

    fireEvent.click(drawer.getByRole("button", { name: "HR Drive" }));
    fireEvent.click(drawer.getByRole("button", { name: "Finance Share" }));
    const hrDrive = within(
      drawer.getByRole("button", { name: "HR Drive" })
        .parentElement as HTMLElement,
    );
    const financeShare = within(
      drawer.getByRole("button", { name: "Finance Share" })
        .parentElement as HTMLElement,
    );

    expect(
      financeShare.getAllByRole("term").map((term) => term.textContent),
    ).toEqual([
      "Source type",
      "Classification",
      "PII handling",
      "Connector values",
    ]);
    expect(financeShare.getByText("Sharepoint Online")).toBeInTheDocument();
    expect(financeShare.getByText("CONFIDENTIAL")).toBeInTheDocument();
    expect(financeShare.getByText("allow")).toBeInTheDocument();
    expect(financeShare.getByText("siteUrl")).toBeInTheDocument();
    expect(
      financeShare.getByText("https://example.sharepoint.com"),
    ).toBeInTheDocument();
    expect(hrDrive.getByText("Google Drive")).toBeInTheDocument();
    expect(hrDrive.getByText("INTERNAL")).toBeInTheDocument();
    expect(hrDrive.getByText("redact")).toBeInTheDocument();
    expect(hrDrive.getByText("folderIds")).toBeInTheDocument();
  });

  it("falls back to the id, with N/A fields, for a data source that is not loaded", () => {
    mockUseListCollections.mockReturnValue({
      data: [{ ...collections[0], data_source_ids: ["missing-source"] }],
      isLoading: false,
    });
    render(<DataDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "HR Collection" }));

    const drawer = within(screen.getByRole("dialog"));
    fireEvent.click(drawer.getByRole("button", { name: "missing-source" }));
    const panel = within(
      drawer.getByRole("button", { name: "missing-source" })
        .parentElement as HTMLElement,
    );
    expect(panel.getAllByText("N/A")).toHaveLength(4);
  });

  it("shows N/A when the collection has no data sources", () => {
    mockUseListCollections.mockReturnValue({
      data: [{ ...collections[0], data_source_ids: [] }],
      isLoading: false,
    });
    render(<DataDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "HR Collection" }));

    const drawer = within(screen.getByRole("dialog"));
    expect(drawer.getByText("Data Sources (0)")).toBeInTheDocument();
    expect(drawer.queryByRole("button", { name: "HR Drive" })).toBeNull();
    expect(drawer.getByText("N/A")).toBeInTheDocument();
  });

  it("closes the collection drawer when Cancel is clicked", () => {
    render(<DataDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "HR Collection" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it.each([
    ["draft", true],
    ["rejected", false],
    ["pending_review", false],
    ["active", false],
  ])(
    "enables the collection drawer Edit button for a %s collection: %s",
    (status, expectedEnabled) => {
      mockUseListCollections.mockReturnValue({
        data: [{ ...collections[0], status }],
        isLoading: false,
      });
      mockUseCapabilityContext.mockReturnValue({
        access: null,
        error: null,
        hasOwnership: jest.fn(),
        isLoading: false,
        isSuperAdmin: false,
        owns: () => true,
        refresh: jest.fn(),
      } as any);

      render(<DataDashboard />);
      fireEvent.click(screen.getByRole("link", { name: "HR Collection" }));

      expect(
        within(screen.getByRole("dialog"))
          .getByRole("button", { name: "Edit collection" })
          .hasAttribute("disabled"),
      ).toBe(!expectedEnabled);
    },
  );

  it("lets a super admin use the drawer Edit button on an unowned draft collection", () => {
    mockUseListCollections.mockReturnValue({
      data: [{ ...collections[0], status: "draft" }],
      isLoading: false,
    });
    mockUseCapabilityContext.mockReturnValue({
      access: null,
      error: null,
      hasOwnership: jest.fn(),
      isLoading: false,
      isSuperAdmin: true,
      owns: () => false,
      refresh: jest.fn(),
    } as any);

    render(<DataDashboard />);
    fireEvent.click(screen.getByRole("link", { name: "HR Collection" }));

    expect(
      within(screen.getByRole("dialog"))
        .getByRole("button", { name: "Edit collection" })
        .hasAttribute("disabled"),
    ).toBe(false);
  });

  it("navigates to the collection editor from the drawer primary action", () => {
    mockUseListCollections.mockReturnValue({
      data: [{ ...collections[0], status: "draft" }],
      isLoading: false,
    });
    mockUseCapabilityContext.mockReturnValue({
      access: null,
      error: null,
      hasOwnership: jest.fn(),
      isLoading: false,
      isSuperAdmin: false,
      owns: () => true,
      refresh: jest.fn(),
    } as any);
    render(<DataDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "HR Collection" }));
    fireEvent.click(screen.getByRole("button", { name: "Edit collection" }));

    expect(mockPush).toHaveBeenCalledWith(
      "/udp-rag/collections/collection-1/edit?returnTo=%2Fudp-rag",
    );
  });

  describe("data sources accordion", () => {
    const financeShare = {
      ...dataSources[0],
      classification: "CONFIDENTIAL",
      connector_type: "sharepoint_online",
      connector_values: { siteUrl: "https://example.sharepoint.com" },
      id: "source-2",
      name: "Finance Share",
      pii_handling: "allow",
    };

    beforeEach(() => {
      mockUseListCollections.mockReturnValue({
        data: [
          { ...collections[0], data_source_ids: ["source-1", "source-2"] },
        ],
        isLoading: false,
      });
      mockUseListDataSources.mockReturnValue({
        data: [...dataSources, financeShare],
        isLoading: false,
      });
    });

    function openCollectionDrawer() {
      render(<DataDashboard />);
      fireEvent.click(screen.getByRole("link", { name: "HR Collection" }));
      return within(screen.getByRole("dialog"));
    }

    it("starts with the section open and every source collapsed", () => {
      const drawer = openCollectionDrawer();

      expect(
        drawer.getByRole("button", { name: "Data Sources (2)" }),
      ).toHaveAttribute("aria-expanded", "true");
      expect(drawer.getByRole("button", { name: "HR Drive" })).toHaveAttribute(
        "aria-expanded",
        "false",
      );
      expect(
        drawer.getByRole("button", { name: "Finance Share" }),
      ).toHaveAttribute("aria-expanded", "false");
      expect(drawer.queryByText("Google Drive")).not.toBeInTheDocument();
      expect(drawer.queryByText("Sharepoint Online")).not.toBeInTheDocument();
    });

    it("expands one source without opening the others", () => {
      const drawer = openCollectionDrawer();

      fireEvent.click(drawer.getByRole("button", { name: "Finance Share" }));

      expect(
        drawer.getByRole("button", { name: "Finance Share" }),
      ).toHaveAttribute("aria-expanded", "true");
      expect(drawer.getByText("Sharepoint Online")).toBeInTheDocument();
      expect(drawer.getByText("CONFIDENTIAL")).toBeInTheDocument();
      expect(drawer.getByRole("button", { name: "HR Drive" })).toHaveAttribute(
        "aria-expanded",
        "false",
      );
      expect(drawer.queryByText("Google Drive")).not.toBeInTheDocument();
    });

    it("keeps expanded sources open independently and collapses each one again", () => {
      const drawer = openCollectionDrawer();
      const hrDriveToggle = drawer.getByRole("button", { name: "HR Drive" });
      const financeShareToggle = drawer.getByRole("button", {
        name: "Finance Share",
      });

      fireEvent.click(hrDriveToggle);
      fireEvent.click(financeShareToggle);
      expect(hrDriveToggle).toHaveAttribute("aria-expanded", "true");
      expect(financeShareToggle).toHaveAttribute("aria-expanded", "true");
      expect(drawer.getByText("Google Drive")).toBeInTheDocument();
      expect(drawer.getByText("Sharepoint Online")).toBeInTheDocument();

      fireEvent.click(hrDriveToggle);
      expect(hrDriveToggle).toHaveAttribute("aria-expanded", "false");
      expect(financeShareToggle).toHaveAttribute("aria-expanded", "true");
      expect(drawer.queryByText("Google Drive")).not.toBeInTheDocument();
      expect(drawer.getByText("Sharepoint Online")).toBeInTheDocument();
    });
  });
});
