import { useState } from "react";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { apiClient } from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import { DataSourcesSection } from "./DataSourcesSection";

jest.mock("@/lib/apiClient", () => ({
  apiClient: { rag: { useListDataSources: jest.fn() } },
  TransitionStatus: { active: "active" },
}));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

const mockUseCapabilityContext = jest.mocked(useCapabilityContext);
let ownedIds: string[] = [];

// The row checkbox carries no per-row name (it is Odyssey's own), so find a
// row by its text and take the checkbox inside it.
function rowCheckbox(name: string) {
  const row = screen.getByText(name).closest("tr") as HTMLElement;
  return within(row).getByRole("checkbox");
}

const dataSources = [
  {
    connector_type: "hr_drive",
    description: "HR policies",
    id: "ds-1",
    name: "HR Knowledge",
    owners: ["owner@okta.com"],
    status: "active",
    total_documents: 12,
    updated_at: "2026-06-28T00:00:00Z",
  },
];

function DataSources({
  initialSelected = [],
  isMyDataSourcesDefault = false,
}: {
  initialSelected?: string[];
  isMyDataSourcesDefault?: boolean;
}) {
  const [selectedDataSourceIds, setSelectedDataSourceIds] =
    useState<string[]>(initialSelected);
  return (
    <OdysseyProvider>
      <DataSourcesSection
        isMyDataSourcesDefault={isMyDataSourcesDefault}
        onSelectionChange={setSelectedDataSourceIds}
        selectedDataSourceIds={selectedDataSourceIds}
      />
    </OdysseyProvider>
  );
}

beforeEach(() => {
  // Own every fixture id used below, so the tests that open on "My data
  // sources" still list them.
  ownedIds = [
    "ds-0",
    "ds-1",
    "ds-2",
    "ds-3",
    "ds-4",
    "ds-5",
    "ds-late",
    "ds-full",
    "ds-sparse",
  ];
  mockUseCapabilityContext.mockReturnValue({
    access: {},
    isLoading: false,
    owns: (_entityType: string, id: string) => ownedIds.includes(id),
  } as never);
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: dataSources,
    isError: false,
    isLoading: false,
  } as never);
});

it("requests only active sources", () => {
  // status: "active" - a collection should only be built from sources that
  // have passed review and been activated.
  render(<DataSources />);
  expect(apiClient.rag.useListDataSources).toHaveBeenCalledWith({
    status: "active",
  });
});

it("lists an active source that falls on the table's second page", async () => {
  // The table shows 5 rows per page, so the 7th source is on its second page
  // and must still be reachable and selectable.
  const rows = Array.from({ length: 6 }, (_, index) => ({
    id: `ds-${index}`,
    name: `Source ${index}`,
    status: "active",
    updated_at: `2026-06-2${8 - index}T00:00:00Z`,
  }));
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [
      ...rows,
      {
        id: "ds-late",
        name: "Beyond first page",
        status: "active",
        updated_at: "2020-01-01T00:00:00Z",
      },
    ],
    isError: false,
    isLoading: false,
  } as never);
  render(<DataSources />);
  await screen.findByText("Source 0");
  expect(screen.queryByText("Beyond first page")).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Next page" }));

  await screen.findByText("Beyond first page");
  const checkbox = rowCheckbox("Beyond first page");
  await userEvent.click(checkbox);
  expect(checkbox).toBeChecked();
});

it("renders data sources and toggles selection via the checkbox", async () => {
  render(<DataSources />);
  await screen.findByText("HR Knowledge");
  const checkbox = rowCheckbox("HR Knowledge");
  expect(checkbox).not.toBeChecked();
  await userEvent.click(checkbox);
  expect(checkbox).toBeChecked();
});

it("lists every data source, with no ownership filter applied, by default", async () => {
  ownedIds = ["ds-1"];
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [
      dataSources[0],
      { id: "ds-other", name: "Someone else's", status: "active" },
    ],
    isError: false,
    isLoading: false,
  } as never);
  render(<DataSources />);

  expect(await screen.findByText("HR Knowledge")).toBeInTheDocument();
  expect(screen.getByText("Someone else's")).toBeInTheDocument();
  expect(screen.queryByText(/Ownership: My Data Sources/i)).toBeNull();
});

it("opens on My data sources when asked to, hiding sources the user does not own", async () => {
  ownedIds = ["ds-1"];
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [
      dataSources[0],
      { id: "ds-other", name: "Someone else's", status: "active" },
    ],
    isError: false,
    isLoading: false,
  } as never);
  render(<DataSources isMyDataSourcesDefault />);

  expect(await screen.findByText("HR Knowledge")).toBeInTheDocument();
  expect(screen.queryByText("Someone else's")).toBeNull();
  expect(screen.getByText(/Ownership: My Data Sources/i)).toBeInTheDocument();
});

it("shows the empty state when there are no data sources", () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [],
    isError: false,
    isLoading: false,
  } as never);
  render(<DataSources />);
  expect(screen.getByText("No data sources available")).toBeInTheDocument();
});

it("shows an error callout when the load fails", () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [],
    isError: true,
    isLoading: false,
  } as never);
  render(<DataSources />);
  expect(screen.getByText("Unable to load data sources.")).toBeInTheDocument();
});

it("sorts the Last updated column by the original timestamp, not the formatted date string", async () => {
  // "01/..." (January) would sort before "12/..." (December) as strings, even
  // though December 2025 is chronologically earlier than January 2026.
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [
      {
        id: "ds-1",
        name: "January source",
        updated_at: "2026-01-05T00:00:00Z",
      },
      {
        id: "ds-2",
        name: "December source",
        updated_at: "2025-12-20T00:00:00Z",
      },
    ],
    isError: false,
    isLoading: false,
  } as never);
  render(<DataSources />);
  await screen.findByText("January source");

  await userEvent.click(
    screen.getByRole("button", { name: "Sort by last updated ascending" }),
  );

  const rows = screen.getAllByRole("row").slice(1);
  expect(rows[0]).toHaveTextContent("December source");
  expect(rows[1]).toHaveTextContent("January source");
});

it("orders columns like the dashboard, with Source last", async () => {
  render(<DataSources />);
  await screen.findByText("HR Knowledge");

  // Sortable headers carry a trailing sort-indicator count (e.g. "Status0"),
  // so match on the label prefix rather than the exact text.
  const headers = screen
    .getAllByRole("columnheader")
    .map((header) => header.textContent?.trim() ?? "")
    .filter(Boolean);
  const labels = [
    "Data sources",
    "Status",
    "Description",
    "Content status",
    "Owners",
    "Last updated",
    "Source",
  ];
  expect(headers).toHaveLength(labels.length);
  labels.forEach((label, index) =>
    expect(headers[index].startsWith(label)).toBe(true),
  );
});

it("links the document count to the source's documents page", async () => {
  render(<DataSources />);

  const link = await screen.findByRole("link", { name: "12" });
  expect(link).toHaveAttribute("href", "/udp-rag/sources/ds-1/documents");
});

it("shows a dash instead of a count link when the source has no documents", async () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [{ ...dataSources[0], total_documents: 0 }],
    isError: false,
    isLoading: false,
  } as never);
  render(<DataSources />);
  await screen.findByText("HR Knowledge");

  expect(screen.queryByRole("link", { name: "12" })).toBeNull();
});

it("shows the connector type as a readable Source, and N/A when it is missing", async () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [
      dataSources[0],
      { id: "ds-2", name: "No connector", status: "active" },
    ],
    isError: false,
    isLoading: false,
  } as never);
  render(<DataSources />);
  await screen.findByText("HR Knowledge");

  const [first, second] = screen.getAllByRole("row").slice(1);
  expect(first).toHaveTextContent("Hr Drive");
  expect(second).toHaveTextContent("N/A");
});

it("renders each cell the same way as the dashboard's Data sources table", async () => {
  jest.mocked(apiClient.rag.useListDataSources).mockReturnValue({
    data: [
      {
        connector_type: "google_drive",
        description:
          "A very long description that goes past the forty eight character preview limit",
        id: "ds-full",
        name: "Full source",
        owners: ["jane.doe@okta.com", "bob@okta.com"],
        status: "pending_review",
        total_documents: 12,
        updated_at: "2026-06-28T00:00:00Z",
      },
      { id: "ds-sparse", name: "Sparse source" },
    ],
    isError: false,
    isLoading: false,
  } as never);
  render(<DataSources />);
  await screen.findByText("Full source");

  const full = screen.getByText("Full source").closest("tr") as HTMLElement;
  // Display status, truncated description, owner summary, UTC date.
  expect(full).toHaveTextContent("PENDING");
  expect(full).toHaveTextContent(
    "A very long description that goes past the forty...",
  );
  expect(full).toHaveTextContent("Jane Doe +1");
  expect(full).toHaveTextContent("Google Drive");
  expect(full).toHaveTextContent("06/28/2026, 12:00 AM");

  const sparse = screen.getByText("Sparse source").closest("tr") as HTMLElement;
  // Missing values fall back to the dashboard's placeholders.
  expect(sparse).toHaveTextContent("Unknown");
  expect(sparse).toHaveTextContent("N/A");
  expect(sparse.querySelectorAll("a")).toHaveLength(0);
});
