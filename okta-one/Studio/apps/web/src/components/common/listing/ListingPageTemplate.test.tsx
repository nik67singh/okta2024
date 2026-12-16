import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ListingPageTemplate } from "./ListingPageTemplate";
import { ListingActionButton } from "./atoms/ListingActionButton";
import type { ListingColumn, ListingFilter } from "./types";
import {
  applyClientSearchFilterSortPagination,
  compareValues,
  createDataFilters,
  createDataViewColumns,
  resolveFilters,
} from "./utils/listing-data";
import { createListingFilterUrl } from "./utils/listing-url";

const mockReplace = jest.fn();
const mockPush = jest.fn();
const mockDataViewMount = jest.fn();
let mockPathname = "/resources";
let mockSearchParams = new URLSearchParams();

jest.mock("next/navigation", () => ({
  usePathname: () => mockPathname,
  useRouter: () => ({ replace: mockReplace, push: mockPush }),
  useSearchParams: () => mockSearchParams,
}));

jest.mock("@okta/odyssey-react-mui/labs", () => ({
  DataView: ({
    emptyPlaceholder,
    filters,
    getData,
    getRowId,
    hasRowSelection,
    initialRowSelection,
    isEmpty,
    isLoading,
    isPaginationMoreDisabled,
    noResultsPlaceholder,
    onRowSelectionChange,
    resultsPerPage = 20,
    rowSelection,
    searchFieldLabel,
    tableLayoutOptions,
    additionalActionButton,
  }: any) => {
    const React = jest.requireActual<typeof import("react")>("react");
    const [availableFilters] = React.useState(filters);
    const [params, setParams] = React.useState<any>({
      filters: availableFilters,
      page: 1,
      resultsPerPage,
    });
    const [rows, setRows] = React.useState<any[]>([]);
    const [uncontrolledSelection, setUncontrolledSelection] = React.useState(
      initialRowSelection ?? {},
    );
    const columns = tableLayoutOptions.columns;
    const selectedRows = rowSelection ?? uncontrolledSelection;

    const updateSelection = (row: any, isSelected: boolean) => {
      const rowId = getRowId ? getRowId(row) : row.id;
      const nextSelection = { ...selectedRows, [rowId]: isSelected };

      if (!rowSelection) {
        setUncontrolledSelection(nextSelection);
      }

      onRowSelectionChange?.(nextSelection);
    };

    React.useEffect(() => {
      setRows(getData(params));
    }, [getData, params]);

    React.useEffect(() => {
      mockDataViewMount();
    }, []);

    const renderRows = rows.length ? (
      rows.map((row) => (
        <tr key={row.id}>
          {hasRowSelection && (
            <td>
              <input
                aria-label={`Select ${row.name}`}
                checked={Boolean(
                  selectedRows[getRowId ? getRowId(row) : row.id],
                )}
                onChange={(event) =>
                  updateSelection(row, event.currentTarget.checked)
                }
                type="checkbox"
              />
            </td>
          )}
          {columns.map((column: any) => (
            <td
              data-size={column.size}
              key={column.id}
            >
              {column.Cell
                ? column.Cell({ row: { original: row } })
                : String(column.accessorFn?.(row) ?? "")}
            </td>
          ))}
          {tableLayoutOptions.rowActionButtons && (
            <td>{tableLayoutOptions.rowActionButtons(row)}</td>
          )}
          {tableLayoutOptions.rowActionMenuItems && (
            <td>{tableLayoutOptions.rowActionMenuItems(row)}</td>
          )}
        </tr>
      ))
    ) : (
      <tr>
        <td>{isEmpty ? emptyPlaceholder : noResultsPlaceholder}</td>
      </tr>
    );

    return (
      <div>
        {additionalActionButton}
        {isLoading && <div role="status">Loading DataView skeleton</div>}
        {searchFieldLabel && (
          <input
            aria-label={searchFieldLabel}
            onChange={(event) =>
              setParams((current: any) => ({
                ...current,
                page: 1,
                search: event.target.value,
              }))
            }
          />
        )}
        {availableFilters?.map((filter: any) => (
          <select
            aria-label={filter.label}
            key={filter.id}
            multiple={filter.variant === "multi-select"}
            onChange={(event) => {
              const value =
                filter.variant === "multi-select"
                  ? Array.from(event.target.selectedOptions).map(
                      (option: any) => ({
                        label: option.label,
                        value: option.value,
                      }),
                    )
                  : event.target.value;

              setParams((current: any) => ({
                ...current,
                filters: availableFilters?.map((availableFilter: any) =>
                  availableFilter.id === filter.id
                    ? { ...availableFilter, value }
                    : availableFilter,
                ),
                page: 1,
              }));
            }}
          >
            <option value="">All</option>
            {filter.options?.map((option: any) => (
              <option
                key={option.value}
                value={option.value}
              >
                {option.label}
              </option>
            ))}
          </select>
        ))}
        <button
          disabled={isPaginationMoreDisabled}
          onClick={() =>
            setParams((current: any) => ({
              ...current,
              page: 2,
              resultsPerPage: 1,
            }))
          }
        >
          Next page
        </button>
        <button
          onClick={() =>
            setParams((current: any) => ({
              ...current,
              page: 1,
              resultsPerPage: undefined,
            }))
          }
        >
          Use default page size
        </button>
        {columns.map((column: any) => (
          <button
            key={column.id}
            onClick={() =>
              setParams((current: any) => ({
                ...current,
                page: 1,
                sort: [{ desc: false, id: column.id }],
              }))
            }
          >
            Sort {column.header}
          </button>
        ))}
        {columns.map((column: any) => (
          <button
            key={`${column.id}-desc`}
            onClick={() =>
              setParams((current: any) => ({
                ...current,
                page: 1,
                sort: [{ desc: true, id: column.id }],
              }))
            }
          >
            Sort {column.header} desc
          </button>
        ))}
        <table>
          <tbody>{renderRows}</tbody>
        </table>
      </div>
    );
  },
  Layout: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
  PageTemplate: ({
    children,
    description,
    primaryCallToActionComponent,
    secondaryCallToActionComponent,
    tertiaryCallToActionComponent,
    title,
  }: {
    children: React.ReactNode;
    description?: string;
    primaryCallToActionComponent?: React.ReactNode;
    secondaryCallToActionComponent?: React.ReactNode;
    tertiaryCallToActionComponent?: React.ReactNode;
    title?: string;
  }) => (
    <section>
      <h1>{title}</h1>
      {description && <p>{description}</p>}
      {primaryCallToActionComponent}
      {secondaryCallToActionComponent}
      {tertiaryCallToActionComponent}
      {children}
    </section>
  ),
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
  function MockTabs({ onChange, tabs, value }: any) {
    const current = tabs.find((tab: any) => tab.value === value) ?? tabs[0];

    return (
      <div>
        {tabs.map((tab: any) => (
          <button
            key={tab.value}
            onClick={() => onChange?.({}, tab.value)}
          >
            {tab.label}
          </button>
        ))}
        {current?.children}
      </div>
    );
  }

  return {
    Box: ({ children, sx: _sx, testId, ...props }: any) => (
      <div
        data-testid={testId}
        {...props}
      >
        {children}
      </div>
    ),
    Banner: ({ onClose, role, severity, testId, text }: any) => (
      <div
        data-severity={severity}
        data-testid={testId}
        role={role}
      >
        {text}
        {onClose && <button onClick={onClose}>Dismiss</button>}
      </div>
    ),
    Button: ({ isDisabled, label, onClick, startIcon, variant }: any) => (
      <button
        data-variant={variant}
        disabled={isDisabled}
        onClick={onClick}
      >
        {startIcon}
        {label}
      </button>
    ),
    Callout: ({ text, title }: any) => (
      <div role="alert">
        {title} {text}
      </div>
    ),
    EmptyState: ({
      description,
      heading,
      PrimaryCallToActionComponent,
      SecondaryCallToActionComponent,
    }: any) => (
      <div>
        <h2>{heading}</h2>
        <p>{description}</p>
        {PrimaryCallToActionComponent}
        {SecondaryCallToActionComponent}
      </div>
    ),
    odysseyTranslate,
    Tabs: MockTabs,
  };
});

type Row = {
  id: string;
  name: string;
  status: string;
};

const rows: Row[] = [
  { id: "2", name: "Beta", status: "draft" },
  { id: "1", name: "Alpha", status: "active" },
];

const columns: ListingColumn<Row>[] = [
  {
    accessor: (row) => row.name,
    header: "Name",
    id: "name",
    renderCell: (row) => <strong>{row.name}</strong>,
    width: 240,
    sortValue: (row) => row.name,
  },
  {
    accessor: (row) => row.status,
    header: "Status",
    id: "status",
  },
];

describe("ListingPageTemplate", () => {
  it("renders custom content inside the shared page chrome", () => {
    render(
      <ListingPageTemplate
        content={<p>Card collection</p>}
        description="Browse resources"
        title="Resources"
      />,
    );

    expect(screen.getByRole("heading", { name: "Resources" })).toBeVisible();
    expect(screen.getByText("Browse resources")).toBeVisible();
    expect(screen.getByText("Card collection")).toBeVisible();
  });

  it.each(["/eval-new/datasets", "/eval-new/datasets/experiment-1"])(
    "selects route tabs for %s and preserves query parameters",
    async (path) => {
      mockPathname = path;
      mockSearchParams = new URLSearchParams("tracking=demo");
      render(
        <ListingPageTemplate
          title="Resources"
          tabBasePath="/eval-new"
          tabs={[
            { id: "play", label: "Play", content: <p>Play panel</p> },
            {
              id: "datasets",
              label: "Datasets",
              content: <p>Dataset panel</p>,
            },
          ]}
        />,
      );
      expect(screen.getByText("Dataset panel")).toBeVisible();
      await userEvent.click(screen.getByText("Datasets"));
      expect(mockPush).not.toHaveBeenCalled();
      await userEvent.click(screen.getByText("Play"));
      expect(mockPush).toHaveBeenCalledWith("/eval-new/play?tracking=demo", {
        scroll: false,
      });
    },
  );

  it.each(["", "view=invalid"])(
    "defaults URL tabs without adding history: %s",
    (query) => {
      mockSearchParams = new URLSearchParams(query);
      render(
        <ListingPageTemplate
          title="Resources"
          tabQueryParam="view"
          tabs={[
            { id: "play", label: "Play", content: <p>Play panel</p> },
            {
              id: "datasets",
              label: "Datasets",
              content: <p>Dataset panel</p>,
            },
          ]}
        />,
      );
      expect(mockReplace).toHaveBeenCalledWith("/resources?view=play", {
        scroll: false,
      });
      expect(screen.getByText("Play panel")).toBeVisible();
    },
  );

  it("reads URL tabs and preserves unrelated parameters on navigation", async () => {
    mockSearchParams = new URLSearchParams("view=datasets&tracking=demo");
    const props = {
      title: "Resources",
      tabQueryParam: "view",
      tabs: [
        { id: "play", label: "Play", content: <p>Play panel</p> },
        { id: "datasets", label: "Datasets", content: <p>Dataset panel</p> },
      ],
    };
    const { rerender } = render(<ListingPageTemplate {...props} />);
    expect(screen.getByText("Dataset panel")).toBeVisible();
    expect(mockReplace).not.toHaveBeenCalled();
    await userEvent.click(screen.getByText("Play"));
    expect(mockPush).toHaveBeenCalledWith(
      "/resources?view=play&tracking=demo",
      { scroll: false },
    );
    mockSearchParams = new URLSearchParams("view=play&tracking=demo");
    rerender(<ListingPageTemplate {...props} />);
    expect(screen.getByText("Play panel")).toBeVisible();
  });

  beforeEach(() => {
    mockPathname = "/resources";
    mockDataViewMount.mockClear();
    mockReplace.mockClear();
    mockPush.mockClear();
    mockSearchParams = new URLSearchParams();
  });

  it("renders data source rows and custom cells", () => {
    render(
      <ListingPageTemplate
        breadcrumbs={<nav aria-label="Breadcrumbs">Home / Resources</nav>}
        columns={columns}
        description="A reusable listing"
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title={(resolvedRows) => `Resources (${resolvedRows.length})`}
      />,
    );

    expect(
      screen.getByRole("heading", { name: "Resources (2)" }),
    ).toBeInTheDocument();
    expect(screen.getByText("A reusable listing")).toBeInTheDocument();
    const breadcrumbs = screen.getByRole("navigation", {
      name: "Breadcrumbs",
    });
    const heading = screen.getByRole("heading", { name: "Resources (2)" });

    expect(breadcrumbs).toHaveTextContent("Home / Resources");
    expect(
      breadcrumbs.compareDocumentPosition(heading) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(screen.getByText("Alpha").tagName).toBe("STRONG");
    expect(screen.getByTestId("listing-data-view-frame")).toBeInTheDocument();
    expect(screen.getByText("Alpha").closest("td")).toHaveAttribute(
      "data-size",
      "240",
    );
  });

  it("renders configured listing notices", () => {
    render(
      <ListingPageTemplate
        columns={columns}
        getRowId={(row) => row.id}
        notice={[
          { severity: "success", text: "Saved successfully" },
          { severity: "warning", text: "Review required" },
          { severity: "error", text: "Unable to save" },
        ]}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    expect(screen.getByText("Saved successfully")).toHaveAttribute(
      "data-severity",
      "success",
    );
    expect(screen.getByText("Saved successfully")).toHaveAttribute(
      "role",
      "status",
    );
    expect(screen.getByText("Review required")).toHaveAttribute(
      "data-severity",
      "warning",
    );
    expect(screen.getByText("Unable to save")).toHaveAttribute(
      "data-severity",
      "error",
    );
    expect(screen.getByText("Unable to save")).toHaveAttribute("role", "alert");
  });

  it("renders query source rows", () => {
    const useList = jest.fn(() => ({
      data: { items: rows },
      isLoading: false,
    }));

    render(
      <ListingPageTemplate<Row, { items: Row[] }>
        columns={columns}
        getRowId={(row) => row.id}
        source={{
          selectRows: (data) => data.items,
          type: "query",
          useList,
        }}
        title="Resources"
      />,
    );

    expect(useList).toHaveBeenCalled();
    expect(screen.getByText("Beta")).toBeInTheDocument();
  });

  it("handles search, filters, sort, and pagination", async () => {
    const user = userEvent.setup();

    render(
      <ListingPageTemplate
        columns={columns}
        filters={[
          {
            id: "status",
            label: "Status",
            options: [{ label: "Active", value: "active" }],
          },
        ]}
        getRowId={(row) => row.id}
        pagination={{ pageSize: 1 }}
        search={{ label: "Search resources" }}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    await user.click(screen.getByText("Next page"));
    expect(screen.getByText("Alpha")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Search resources"), "Alpha");
    expect(screen.getByText("Alpha")).toBeInTheDocument();
    expect(screen.queryByText("Beta")).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Status"), "active");
    expect(screen.getByText("Alpha")).toBeInTheDocument();

    await user.click(screen.getByText("Sort Name"));
    expect(screen.getByText("Alpha")).toBeInTheDocument();
  });

  it("searches rows by name only", async () => {
    const user = userEvent.setup();

    render(
      <ListingPageTemplate
        columns={columns}
        getRowId={(row) => row.id}
        noResultsState={{
          description: "No matches",
          title: "No name matches",
        }}
        search={{ label: "Search resources" }}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    await user.type(screen.getByLabelText("Search resources"), "active");

    expect(screen.getByText("No name matches")).toBeInTheDocument();
    expect(screen.queryByText("Alpha")).not.toBeInTheDocument();
  });

  it("searches by a header that contains name", async () => {
    const user = userEvent.setup();
    const resourceColumns: ListingColumn<Row>[] = [
      {
        accessor: (row) => row.name,
        header: "Expert agent name",
        id: "skillName",
      },
      {
        accessor: (row) => row.status,
        header: "Status",
        id: "status",
      },
    ];

    render(
      <ListingPageTemplate
        columns={resourceColumns}
        getRowId={(row) => row.id}
        search={{ label: "Search resources" }}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    await user.type(screen.getByLabelText("Search resources"), "Alpha");

    expect(screen.getByText("Alpha")).toBeInTheDocument();
    expect(screen.queryByText("Beta")).not.toBeInTheDocument();
  });

  it("supports multi-select filters", async () => {
    const user = userEvent.setup();

    render(
      <ListingPageTemplate
        columns={columns}
        filters={[
          {
            id: "status",
            label: "Status",
            options: [
              { label: "Active", value: "active" },
              { label: "Draft", value: "draft" },
            ],
            variant: "multi-select",
          },
        ]}
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    await user.selectOptions(screen.getByLabelText("Status"), [
      "active",
      "draft",
    ]);

    expect(screen.getByText("Alpha")).toBeInTheDocument();
    expect(screen.getByText("Beta")).toBeInTheDocument();

    await user.deselectOptions(screen.getByLabelText("Status"), "draft");

    expect(screen.getByText("Alpha")).toBeInTheDocument();
    expect(screen.queryByText("Beta")).not.toBeInTheDocument();
  });

  it("seeds filter values from URL query params", async () => {
    mockSearchParams = new URLSearchParams("status=active");

    render(
      <ListingPageTemplate
        columns={columns}
        filters={[
          {
            id: "status",
            label: "Status",
            options: [
              { label: "Active", value: "active" },
              { label: "Draft", value: "draft" },
            ],
            variant: "multi-select",
          },
        ]}
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Alpha")).toBeInTheDocument();
      expect(screen.queryByText("Beta")).not.toBeInTheDocument();
    });
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("updates URL query params when filters change", async () => {
    const user = userEvent.setup();
    mockSearchParams = new URLSearchParams("tab=agents");

    render(
      <ListingPageTemplate
        columns={columns}
        filters={[
          {
            id: "status",
            label: "Status",
            options: [
              { label: "Active", value: "active" },
              { label: "Draft", value: "draft" },
            ],
            variant: "multi-select",
          },
        ]}
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    await user.selectOptions(screen.getByLabelText("Status"), [
      "active",
      "draft",
    ]);

    await waitFor(() => {
      expect(mockReplace).toHaveBeenLastCalledWith(
        "/resources?tab=agents&status=active%2Cdraft",
        { scroll: false },
      );
    });
  });

  it("keeps DataView mounted when URL-synced filter values change", async () => {
    const user = userEvent.setup();
    const template = (
      <ListingPageTemplate
        columns={columns}
        filters={[
          {
            id: "status",
            label: "Status",
            options: [
              { label: "Active", value: "active" },
              { label: "Draft", value: "draft" },
            ],
            variant: "multi-select",
          },
        ]}
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title="Resources"
      />
    );

    const { rerender } = render(template);

    expect(mockDataViewMount).toHaveBeenCalledTimes(1);

    await user.selectOptions(screen.getByLabelText("Status"), "active");
    mockSearchParams = new URLSearchParams("status=active");
    rerender(template);

    expect(mockDataViewMount).toHaveBeenCalledTimes(1);

    await user.selectOptions(screen.getByLabelText("Status"), [
      "active",
      "draft",
    ]);

    await waitFor(() => {
      expect(mockReplace).toHaveBeenLastCalledWith(
        "/resources?status=active%2Cdraft",
        { scroll: false },
      );
    });
    expect(mockDataViewMount).toHaveBeenCalledTimes(1);
  });

  it("refreshes DataView filters when async filter options change", () => {
    const createFilters = (categoryOptions: string[]): ListingFilter<Row>[] => [
      {
        id: "category",
        label: "Category",
        options: categoryOptions.map((category) => ({
          label: category,
          value: category.toLowerCase(),
        })),
        variant: "multi-select",
      },
    ];

    const { rerender } = render(
      <ListingPageTemplate
        columns={columns}
        filters={createFilters([])}
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    expect(screen.getByLabelText("Category")).toBeInTheDocument();
    expect(
      screen.queryByRole("option", { name: "Legal" }),
    ).not.toBeInTheDocument();

    rerender(
      <ListingPageTemplate
        columns={columns}
        filters={createFilters(["Legal", "Support"])}
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    expect(screen.getByRole("option", { name: "Legal" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Support" })).toBeInTheDocument();
  });

  it("does not clear URL filters while async filter options are loading", () => {
    const createFilters = (categoryOptions: string[]): ListingFilter<Row>[] => [
      {
        id: "category",
        label: "Category",
        options: categoryOptions.map((category) => ({
          label: category,
          value: category,
        })),
        variant: "multi-select",
      },
    ];
    mockSearchParams = new URLSearchParams("category=Legal");

    const { rerender } = render(
      <ListingPageTemplate
        columns={columns}
        filters={createFilters([])}
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    rerender(
      <ListingPageTemplate
        columns={columns}
        filters={createFilters([])}
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    rerender(
      <ListingPageTemplate
        columns={columns}
        filters={createFilters(["Legal", "Support"])}
        getRowId={(row) => row.id}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    expect(mockReplace).not.toHaveBeenCalledWith("/resources", {
      scroll: false,
    });
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("supports selecting multiple DataView rows", async () => {
    const user = userEvent.setup();
    const onSelectionChange = jest.fn();

    render(
      <ListingPageTemplate
        columns={columns}
        getRowId={(row) => row.id}
        selection={{ onChange: onSelectionChange }}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    await user.click(screen.getByLabelText("Select Alpha"));
    expect(onSelectionChange).toHaveBeenLastCalledWith({ "1": true });

    await user.click(screen.getByLabelText("Select Beta"));
    expect(onSelectionChange).toHaveBeenLastCalledWith({
      "1": true,
      "2": true,
    });
  });

  it("renders loading, error, empty, and no-results states", async () => {
    const user = userEvent.setup();
    const { rerender } = render(
      <ListingPageTemplate
        columns={columns}
        getRowId={(row) => row.id}
        source={{ isLoading: true, rows: [], type: "data" }}
        title="Resources"
      />,
    );
    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.getByText("Loading DataView skeleton")).toHaveAttribute(
      "role",
      "status",
    );
    await user.click(
      screen.getByRole("button", { name: "Use default page size" }),
    );

    rerender(
      <ListingPageTemplate
        columns={columns}
        getRowId={(row) => row.id}
        source={{ error: new Error("Nope"), rows: [], type: "data" }}
        title="Resources"
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Nope");

    rerender(
      <ListingPageTemplate
        columns={columns}
        emptyState={{ description: "Nothing exists", title: "Empty" }}
        getRowId={(row) => row.id}
        source={{ rows: [], type: "data" }}
        title="Resources"
      />,
    );
    expect(screen.getByText("Empty")).toBeInTheDocument();
    expect(screen.getByTestId("listing-data-view-frame")).toBeInTheDocument();
    expect(screen.getByText("Empty").closest("td")).toBeInTheDocument();

    rerender(
      <ListingPageTemplate
        columns={columns}
        getRowId={(row) => row.id}
        noResultsState={{ description: "No matches", title: "No results" }}
        search={{ label: "Search resources" }}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    await userEvent.type(screen.getByLabelText("Search resources"), "zzz");
    expect(screen.getByText("No results")).toBeInTheDocument();
    expect(screen.getByText("Next page")).toBeDisabled();
  });

  it("switches tab listing configs", async () => {
    const user = userEvent.setup();

    render(
      <ListingPageTemplate
        tabs={[
          {
            columns,
            getRowId: (row) => (row as Row).id,
            id: "first",
            label: "First",
            source: { rows: [rows[0]], type: "data" },
          },
          {
            columns,
            getRowId: (row) => (row as Row).id,
            id: "second",
            label: "Second",
            source: { rows: [rows[1]], type: "data" },
          },
        ]}
        title="Resources"
      />,
    );

    expect(screen.getByText("Beta")).toBeInTheDocument();
    await user.click(screen.getByText("Second"));
    expect(screen.getByText("Alpha")).toBeInTheDocument();
  });
  it("supports a blank content tab alongside a table tab", async () => {
    render(
      <ListingPageTemplate<Row>
        title="Resources"
        tabs={[
          { id: "play", label: "Play", content: null },
          {
            id: "table",
            label: "Datasets",
            columns,
            getRowId: (row) => row.id,
            source: { type: "data", rows: [rows[0]] },
          },
        ]}
      />,
    );
    expect(screen.queryByText("Beta")).not.toBeInTheDocument();
    await userEvent.click(screen.getByText("Datasets"));
    expect(screen.getByText("Beta")).toBeVisible();
    await userEvent.click(screen.getByText("Play"));
    expect(screen.queryByText("Beta")).not.toBeInTheDocument();
  });
  it("renders custom content in the page header action area", () => {
    render(
      <ListingPageTemplate<never>
        content={<div>Page content</div>}
        headerAction={<div role="status">Connected to Dex</div>}
        title="Resources"
      />,
    );

    expect(screen.getByText("Connected to Dex")).toBeVisible();
  });
  it("renders page, toolbar, row, and state actions", async () => {
    const user = userEvent.setup();
    const onPrimary = jest.fn();
    const onSecondary = jest.fn();
    const onTertiary = jest.fn();
    const onRowAction = jest.fn();

    render(
      <ListingPageTemplate
        columns={columns}
        getRowId={(row) => row.id}
        primaryAction={{
          label: "Create",
          onClick: onPrimary,
          startIcon: <span>+</span>,
        }}
        rowActionButtons={(row) => (
          <button onClick={() => onRowAction(row.id)}>Open {row.name}</button>
        )}
        rowActionMenuItems={(row) => <button>Menu {row.name}</button>}
        secondaryActions={[
          { isHidden: true, label: "Hidden secondary" },
          { label: "Export", onClick: onSecondary },
        ]}
        source={{ rows, type: "data" }}
        tertiaryAction={{
          isDisabled: true,
          label: "More",
          onClick: onTertiary,
          variant: "tertiary",
        }}
        title="Resources"
        toolbarActions={<button>Refresh toolbar</button>}
      />,
    );

    await user.click(screen.getByRole("button", { name: "+ Create" }));
    await user.click(screen.getByRole("button", { name: "Export" }));
    await user.click(screen.getByRole("button", { name: "Open Alpha" }));

    expect(onPrimary).toHaveBeenCalled();
    expect(onSecondary).toHaveBeenCalled();
    expect(onRowAction).toHaveBeenCalledWith("1");
    expect(screen.getByRole("button", { name: "More" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "More" })).toHaveAttribute(
      "data-variant",
      "tertiary",
    );
    expect(screen.getByText("Refresh toolbar")).toBeInTheDocument();
    expect(screen.getByText("Menu Beta")).toBeInTheDocument();
    expect(screen.queryByText("Hidden secondary")).not.toBeInTheDocument();
  });

  it("renders dismissible and custom notices", async () => {
    const user = userEvent.setup();
    const onClose = jest.fn();

    render(
      <ListingPageTemplate
        columns={columns}
        getRowId={(row) => row.id}
        notice={[
          {
            isDismissible: true,
            onClose,
            role: "alert",
            severity: "info",
            testId: "info-notice",
            text: "Heads up",
          },
          <aside key="custom-notice">Custom notice</aside>,
        ]}
        source={{ rows, type: "data" }}
        title="Resources"
      />,
    );

    expect(screen.getByTestId("info-notice")).toHaveAttribute("role", "alert");
    expect(screen.getByText("Custom notice")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("renders custom empty and error state actions", async () => {
    const user = userEvent.setup();
    const onEmptyPrimary = jest.fn();
    const onEmptySecondary = jest.fn();
    const refresh = jest.fn();
    const { rerender } = render(
      <ListingPageTemplate
        columns={columns}
        emptyState={{
          description: "Create the first resource",
          primaryAction: { label: "Add resource", onClick: onEmptyPrimary },
          secondaryAction: {
            label: "Import resources",
            onClick: onEmptySecondary,
          },
          title: "No resources",
        }}
        getRowId={(row) => row.id}
        source={{ rows: [], type: "data" }}
        title="Resources"
      />,
    );

    await user.click(screen.getByRole("button", { name: "Add resource" }));
    await user.click(screen.getByRole("button", { name: "Import resources" }));
    expect(onEmptyPrimary).toHaveBeenCalled();
    expect(onEmptySecondary).toHaveBeenCalled();

    rerender(
      <ListingPageTemplate
        columns={columns}
        errorState={{ description: "Try again later", title: "Could not load" }}
        getRowId={(row) => row.id}
        source={{
          error: "Backend unavailable",
          onRefresh: refresh,
          rows: [],
          type: "data",
        }}
        title="Resources"
      />,
    );

    expect(screen.getByText("Could not load")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(refresh).toHaveBeenCalled();
  });

  it("separates the sort label from the visible header without changing column identity or values", () => {
    const accessor = (row: Row) => row.name;
    const column = createDataViewColumns<Row>([
      {
        id: "name",
        header: "Expert agent name",
        sortLabel: "expert agent name",
        accessor,
      },
    ])[0];
    expect(column.header).toBe("expert agent name");
    expect(typeof column.Header).toBe("function");
    if (typeof column.Header === "function") {
      expect(column.Header({} as never)).toBe("Expert agent name");
    }
    expect(column.id).toBe("name");
    expect(column.accessorKey).toBe("name");
    expect(column.accessorFn?.(rows[0])).toBe(rows[0].name);
    expect(column.enableSorting).toBe(true);
  });

  it.each([undefined, "", "   "])(
    "keeps existing column labels without a usable sort label: %j",
    (sortLabel) => {
      const column = createDataViewColumns<Row>([
        { id: "name", header: "API name", sortLabel },
      ])[0];
      expect(column.header).toBe("API name");
      expect(column.Header).toBeUndefined();
    },
  );

  it("does not replace non-sortable or display-only headings", () => {
    const columns = createDataViewColumns<Row>([
      { id: "name", header: "Name", enableSorting: false, sortLabel: "name" },
      { id: "actions", header: "", sortLabel: "actions" },
    ]);
    expect(columns.map((column) => column.header)).toEqual(["Name", ""]);
    for (const column of columns) {
      expect(column.Header).toBeUndefined();
      expect(column.enableSorting).toBe(false);
    }
  });

  it("preserves alignment for an individual data column", () => {
    const [status, name] = createDataViewColumns<Row>([
      { id: "status", header: "Status", align: "left" },
      { id: "name", header: "Name" },
    ]);
    expect(status.muiTableBodyCellProps).toEqual({ align: "left" });
    expect(status.muiTableHeadCellProps).toEqual({ align: "left" });
    expect(name.muiTableBodyCellProps).toBeUndefined();
  });

  it("renders an invalid Date from an accessor as an empty cell instead of throwing", () => {
    const [column] = createDataViewColumns<Row>([
      { accessor: () => new Date("not-a-date"), header: "Date", id: "date" },
    ]);

    expect(column.Cell?.({ row: { original: rows[0] } } as never)).toBe("");
  });

  it("maps listing utility config into DataView config", () => {
    const date = new Date("2026-01-01T00:00:00Z");
    const utilityColumns: ListingColumn<Row>[] = [
      {
        accessor: () => null,
        header: "Empty",
        id: "empty",
      },
      {
        accessor: () => date,
        enableSorting: false,
        grow: 2,
        hasTextWrapping: true,
        header: "Date",
        id: "date",
        maxSize: 200,
        minSize: 100,
        size: 150,
      },
      {
        enableSorting: true,
        header: "",
        id: "actions",
        maxSize: 56,
        minSize: 48,
        width: 56,
      },
    ];

    const dataColumns = createDataViewColumns(utilityColumns);
    expect(dataColumns[0].header).toBe("Empty");
    expect(dataColumns[0].Header).toBeUndefined();

    expect(dataColumns[0].accessorFn?.(rows[0])).toBe("");
    expect(dataColumns[0].Cell?.({ row: { original: rows[0] } } as never)).toBe(
      "",
    );
    expect(dataColumns[1].Cell?.({ row: { original: rows[0] } } as never)).toBe(
      "01/01/2026, 12:00 AM",
    );
    expect(dataColumns[1]).toEqual(
      expect.objectContaining({
        enableSorting: false,
        grow: 2,
        hasTextWrapping: true,
        maxSize: 200,
        minSize: 100,
        size: 150,
      }),
    );
    expect(dataColumns[2]).toEqual(
      expect.objectContaining({
        enableColumnFilter: false,
        enableHiding: false,
        enableSorting: false,
        size: 56,
      }),
    );
    expect(dataColumns[2].muiTableBodyCellProps).toEqual(
      expect.objectContaining({ align: "right" }),
    );

    const sizedDisplayColumn = createDataViewColumns<Row>([
      {
        header: "",
        id: "actions",
        size: 64,
      },
    ])[0];
    expect(sizedDisplayColumn.size).toBe(64);
    expect(sizedDisplayColumn.muiTableBodyCellProps).toEqual(
      expect.objectContaining({
        sx: expect.objectContaining({ inlineSize: 64 }),
      }),
    );
    expect(sizedDisplayColumn.muiTableHeadCellProps).toEqual(
      expect.objectContaining({
        sx: expect.objectContaining({ inlineSize: 64 }),
      }),
    );
    expect(createDataFilters()).toBeUndefined();
    expect(
      createDataFilters([
        {
          description: "By status",
          id: "status",
          label: "Status",
          options: [{ label: "Active", value: "active" }],
          value: "active",
          variant: "select",
        },
      ]),
    ).toEqual([
      expect.objectContaining({
        description: "By status",
        id: "status",
        label: "Status",
        value: "active",
        variant: "select",
      }),
    ]);
    expect(
      createListingFilterUrl(
        "/resources",
        new URLSearchParams("status=active&tab=agents"),
        [
          {
            id: "status",
            label: "Status",
            options: [{ label: "Active", value: "active" }],
            variant: "multi-select",
          },
        ],
        [{ id: "status", label: "Status", value: undefined }],
      ),
    ).toBe("/resources?tab=agents");
    expect(
      createListingFilterUrl(
        "/resources",
        new URLSearchParams("category=Legal&tab=agents"),
        [
          {
            id: "category",
            label: "Category",
            options: [],
            variant: "multi-select",
          },
        ],
        [{ id: "category", label: "Category", value: [] }],
      ),
    ).toBe("/resources?category=Legal&tab=agents");
  });

  it("covers listing filtering and sorting edge cases", () => {
    const edgeRows = [
      { id: "1", name: "Alpha", status: "active" },
      { id: "2", name: "Beta", status: "draft" },
      { id: "3", name: "Gamma", status: "archived" },
    ];
    const configuredFilters: ListingFilter<Row>[] = [
      { id: "status", label: "Status", value: ["draft"] },
    ];

    expect(resolveFilters(() => configuredFilters, edgeRows)).toBe(
      configuredFilters,
    );
    expect(resolveFilters(configuredFilters, edgeRows)).toBe(configuredFilters);

    expect(
      applyClientSearchFilterSortPagination({
        columns,
        rows: edgeRows,
        search: 123 as unknown as string,
      }),
    ).toHaveLength(3);
    expect(
      applyClientSearchFilterSortPagination({
        columns,
        rows: edgeRows,
        search: "beta",
        searchConfig: {
          label: "Search",
          matcher: (row, search) => row.name.toLowerCase() === search,
        },
      }),
    ).toEqual([edgeRows[1]]);
    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: configuredFilters,
        rows: edgeRows,
      }),
    ).toEqual([edgeRows[1]]);
    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: configuredFilters,
        rows: edgeRows,
        runtimeFilters: [
          { id: "status", value: ["active", "archived"] } as never,
        ],
      }),
    ).toEqual([edgeRows[0], edgeRows[2]]);
    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: [
          {
            id: "status",
            label: "Status",
            options: [
              { label: "Active", value: "active" },
              { label: "Inactive", value: "inactive" },
            ],
            value: "active",
            variant: "select",
          },
        ],
        rows: [
          { id: "1", name: "Alpha", status: "active" },
          { id: "2", name: "Beta", status: "inactive" },
        ],
      }),
    ).toEqual([{ id: "1", name: "Alpha", status: "active" }]);
    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: configuredFilters,
        rows: edgeRows,
        runtimeFilters: [{ id: "status", value: [] } as never],
      }),
    ).toEqual(edgeRows);
    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: configuredFilters,
        rows: edgeRows,
        runtimeFilters: [{ id: "missing", value: "anything" } as never],
      }),
    ).toEqual(edgeRows);
    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: [{ id: "missing", label: "Missing", value: "anything" }],
        rows: edgeRows,
      }),
    ).toEqual([]);
    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: [
          {
            id: "status",
            label: "Status",
            matcher: (row, value) => value.includes(row.status),
          },
        ],
        rows: edgeRows,
        runtimeFilters: [
          {
            id: "status",
            value: [{ label: "Active", value: "active" }],
          } as never,
        ],
      }),
    ).toEqual([edgeRows[0]]);
    expect(
      applyClientSearchFilterSortPagination({
        columns,
        page: 0,
        resultsPerPage: 2,
        rows: edgeRows,
        shouldFilter: false,
        shouldSort: false,
      }),
    ).toEqual(edgeRows.slice(0, 2));

    const numberColumns: ListingColumn<Row>[] = [
      {
        accessor: (row) => row.id,
        header: "Name",
        id: "name",
        sortValue: (row) => Number(row.id),
      },
    ];
    expect(
      applyClientSearchFilterSortPagination({
        columns: numberColumns,
        rows: edgeRows,
        sort: [{ desc: true, id: "name" }],
      }).map((row) => row.id),
    ).toEqual(["3", "2", "1"]);

    const invalidDateColumns: ListingColumn<Row>[] = [
      {
        accessor: (row) => row.name,
        header: "Name",
        id: "name",
        sortValue: (row) => (row.id === "1" ? new Date("bad") : NaN),
      },
    ];
    expect(
      applyClientSearchFilterSortPagination({
        columns: invalidDateColumns,
        rows: edgeRows,
        sort: [{ id: "name" }],
      }),
    ).toEqual(edgeRows);

    expect(
      applyClientSearchFilterSortPagination({
        columns: [
          {
            accessor: (row) => row.name,
            header: "Name",
            id: "name",
            sortValue: (row) =>
              new Date(row.id === "1" ? "2026-01-01" : "2025-01-01"),
          },
        ],
        rows: edgeRows.slice(0, 2),
        sort: [{ id: "name" }],
      }).map((row) => row.id),
    ).toEqual(["2", "1"]);
  });

  it("keeps unowned rows visible after the user clears a default filter", () => {
    const ownershipRows = [
      { id: "owned", name: "Owned", owner: true, status: "active" },
      { id: "other", name: "Other", owner: false, status: "active" },
    ];
    const configuredFilters: ListingFilter<(typeof ownershipRows)[number]>[] = [
      {
        id: "ownership",
        label: "Ownership",
        matcher: (row, value) =>
          (Array.isArray(value) ? value : [value]).includes("mine")
            ? row.owner
            : true,
        options: [{ label: "My Data Sources", value: "mine" }],
        value: "mine",
        variant: "select",
      },
    ];

    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: configuredFilters,
        rows: ownershipRows,
      }).map((row) => row.id),
    ).toEqual(["owned"]);

    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: configuredFilters,
        rows: ownershipRows,
        runtimeFilters: [],
      }).map((row) => row.id),
    ).toEqual(["owned", "other"]);
  });

  it("covers listing branch-only states", async () => {
    const user = userEvent.setup();
    const refresh = jest.fn();
    const useFetchingList = jest.fn(() => ({
      data: undefined,
      isFetching: true,
    }));

    const { rerender } = render(
      <ListingPageTemplate<Row, { items: Row[] }>
        columns={columns}
        getRowId={(row) => row.id}
        notice={(state) => ({
          severity: "info",
          text: `Loaded ${state.rows.length}`,
        })}
        source={{
          options: { page: 1 },
          selectRows: (data) => data.items,
          type: "query",
          useList: useFetchingList,
        }}
        title={(resolvedRows) => `Resources ${resolvedRows.length}`}
      />,
    );

    expect(useFetchingList).toHaveBeenCalledWith({ page: 1 });
    expect(
      screen.getByRole("heading", { name: "Resources 0" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Loaded 0")).toBeInTheDocument();
    expect(screen.getByText("Loading DataView skeleton")).toHaveAttribute(
      "role",
      "status",
    );

    rerender(
      <ListingPageTemplate
        columns={columns}
        emptyState={{
          description: "Hidden empty actions",
          primaryAction: { isHidden: true, label: "Hidden primary" },
          secondaryAction: { isHidden: true, label: "Hidden secondary" },
          title: "No resources",
        }}
        getRowId={(row) => row.id}
        source={{ rows: [], type: "data" }}
        title="Resources"
      />,
    );

    expect(screen.getByText("No resources")).toBeInTheDocument();
    expect(screen.queryByText("Hidden primary")).not.toBeInTheDocument();
    expect(screen.queryByText("Hidden secondary")).not.toBeInTheDocument();

    rerender(
      <ListingPageTemplate
        columns={columns}
        errorState={{
          description: "Use the configured action",
          primaryAction: { label: "Configured retry", onClick: refresh },
          title: "Configured error",
        }}
        getRowId={(row) => row.id}
        source={{ error: {}, rows: [], type: "data" }}
        title="Resources"
      />,
    );

    await user.click(screen.getByRole("button", { name: "Configured retry" }));
    expect(refresh).toHaveBeenCalledTimes(1);

    rerender(
      <ListingPageTemplate
        columns={columns}
        getRowId={(row) => row.id}
        source={{ error: {}, rows: [], type: "data" }}
        title="Resources"
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Something went wrong Unable to load items.",
    );

    rerender(
      <ListingPageTemplate<Row, { items: Row[] }>
        columns={columns}
        getRowId={(row) => row.id}
        source={{
          selectRows: (data) => data.items,
          type: "query",
          useList: () => ({ error: "", isError: true }),
        }}
        title="Resources"
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Something went wrong Unable to load items.",
    );

    rerender(
      <ListingPageTemplate
        tabs={[]}
        title={(resolvedRows) => `Tabbed ${resolvedRows.length}`}
      />,
    );
    expect(
      screen.getByRole("heading", { name: "Tabbed 0" }),
    ).toBeInTheDocument();
  });

  it("covers standalone listing action and utility fallback branches", () => {
    const { rerender } = render(
      <ListingActionButton
        action={{ label: "Standalone" }}
        fallbackVariant={undefined as never}
      />,
    );

    expect(screen.getByRole("button", { name: "Standalone" })).toHaveAttribute(
      "data-variant",
      "secondary",
    );

    rerender(
      <ListingActionButton
        action={undefined}
        fallbackVariant="secondary"
      />,
    );
    expect(
      screen.queryByRole("button", { name: "Standalone" }),
    ).not.toBeInTheDocument();

    expect(
      applyClientSearchFilterSortPagination({
        columns,
        filters: [{ id: "status", label: "Status", value: [] }],
        rows,
      }),
    ).toEqual(rows);

    expect(
      applyClientSearchFilterSortPagination({
        columns: [{ header: "Name", id: "name" }],
        rows,
        search: "alpha",
      }),
    ).toEqual([]);

    expect(
      applyClientSearchFilterSortPagination({
        columns: [
          {
            accessor: (row) => row.name,
            header: "Name",
            id: "name",
          },
        ],
        rows,
        sort: [{ id: "name" }],
      }).map((row) => row.name),
    ).toEqual(["Alpha", "Beta"]);

    expect(
      applyClientSearchFilterSortPagination({
        columns: [
          {
            accessor: (row) => row.name,
            header: "Name",
            id: "name",
            sortValue: (row) => (row.id === "1" ? null : row.name),
          },
        ],
        rows,
        sort: [{ desc: true, id: "name" }],
      }).map((row) => row.name),
    ).toEqual(["Beta", "Alpha"]);

    expect(
      applyClientSearchFilterSortPagination({
        columns: [
          {
            accessor: (row) => row.name,
            header: "Name",
            id: "name",
            sortValue: (row) => (row.id === "1" ? null : row.name),
          },
        ],
        rows: [rows[1], rows[0]],
        sort: [{ id: "name" }],
      }).map((row) => row.name),
    ).toEqual(["Alpha", "Beta"]);

    expect(compareValues(null, "Beta")).toBe(-1);
    expect(compareValues("Beta", null)).toBe(1);
  });
});
