import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { DatasetPicker } from "./DatasetPicker";

const mockListDatasets = jest.fn();
const mockDataView = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      useListDatasets: () =>
        jest.requireActual("@tanstack/react-query").useQuery({
          queryKey: ["studio", "eval", "datasets", { all: true }],
          queryFn: mockListDatasets,
        }),
    },
  },
}));
const mockCanUsePolicy = jest.fn(() => true);
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isLoading: false,
    isSuperAdmin: true,
    canUsePolicy: mockCanUsePolicy,
    access: { email: "Alex" },
  }),
}));
jest.mock("../dataset-experiments/UploadDatasetDialog", () => {
  const { createPortal } = jest.requireActual("react-dom");
  return {
    UploadDatasetDialog: ({
      onUploaded,
    }: {
      onUploaded: (dataset: {
        id: string;
        name: string;
        example_count: number;
      }) => void;
    }) =>
      createPortal(
        <button
          onClick={() =>
            onUploaded({
              id: "new-dataset",
              name: "Draft dataset",
              example_count: 2,
            })
          }
        >
          Save uploaded dataset
        </button>,
        document.body,
      ),
  };
});
jest.mock("@okta/odyssey-react-mui/labs", () => ({
  DataView: ({
    additionalActionButton,
    getData,
    tableLayoutOptions,
    filters,
    isLoading,
    isEmpty,
  }: {
    additionalActionButton: React.ReactNode;
    getData: (
      options: Record<string, unknown>,
    ) => Promise<{ id: string; name: string }[]>;
    filters: unknown[];
    isLoading: boolean;
    isEmpty: boolean;
    tableLayoutOptions: {
      columns: {
        Cell?: React.ComponentType<{
          row: { original: { id: string; name: string } };
        }>;
      }[];
      hasSorting: boolean;
    };
  }) => {
    const [rows, setRows] = jest.requireActual("react").useState([]);
    mockDataView({ getData, tableLayoutOptions, filters, isLoading, isEmpty });
    jest.requireActual("react").useEffect(() => {
      void getData({}).then(setRows);
    }, [getData]);
    const SelectionCell = tableLayoutOptions.columns[0].Cell;
    return (
      <div>
        {additionalActionButton}
        {rows.map((row: { id: string; name: string }) => (
          <div key={row.id}>
            {SelectionCell && <SelectionCell row={{ original: row }} />}
            <span>{row.name}</span>
          </div>
        ))}
      </div>
    );
  },
}));

beforeEach(() => {
  mockDataView.mockClear();
  mockListDatasets.mockReset().mockResolvedValue([]);
});

it("uses DataView loading while keeping toolbar actions visible", async () => {
  mockListDatasets.mockReturnValue(new Promise(() => undefined));
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <DatasetPicker
          onClose={jest.fn()}
          onConfirm={jest.fn()}
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  expect(mockDataView).toHaveBeenLastCalledWith(
    expect.objectContaining({ isLoading: true, isEmpty: false }),
  );
  const dateColumn = mockDataView.mock.calls
    .at(-1)[0]
    .tableLayoutOptions.columns.find(
      (column: { accessorKey: string }) => column.accessorKey === "updated_at",
    );
  expect(dateColumn.header).toBe("Last Updated");
  const { unmount } = render(
    <OdysseyProvider>
      <dateColumn.Cell
        row={{ original: { id: "legacy", uploaded_at: "2026-09-20" } }}
      />
    </OdysseyProvider>,
  );
  expect(screen.getByText("-")).toBeVisible();
  unmount();
  expect(screen.getByRole("button", { name: "Upload dataset" })).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Use selected dataset" }),
  ).toHaveAttribute("aria-disabled", "true");
  await act(async () => {});
});

it("selects a dataset and filters before sorting and paginating", async () => {
  const user = userEvent.setup();
  const onConfirm = jest.fn();
  mockListDatasets.mockResolvedValue([
    {
      id: "first",
      name: "Alpha",
      description: "shared",
      uploaded_by: "Alex",
      example_count: 10,
      updated_at: "2026-09-01T10:00:00+10:00",
    },
    {
      id: "second",
      name: "Beta",
      description: "shared",
      uploaded_by: "Alex",
      example_count: 2,
      updated_at: "2026-09-01T01:00:00Z",
    },
    { id: "third", name: "Gamma", uploaded_by: "Sam", example_count: 1 },
  ]);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <DatasetPicker
          onClose={jest.fn()}
          onConfirm={onConfirm}
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );

  const radio = await screen.findByRole("radio", {
    name: "Select dataset: Beta",
  });
  expect(mockDataView.mock.lastCall[0].tableLayoutOptions.hasSorting).toBe(
    true,
  );
  expect(
    mockDataView.mock.lastCall[0].tableLayoutOptions.columns[0].enableSorting,
  ).toBe(false);
  expect(mockDataView.mock.lastCall[0].tableLayoutOptions.columns[0]).toEqual(
    expect.objectContaining({ id: "selection", accessorKey: "selection" }),
  );
  expect(mockDataView.mock.lastCall[0].filters[0].id).toBe("uploaded_by");
  expect(mockDataView.mock.lastCall[0].filters[0].options).toEqual([
    { value: "mine", label: "My datasets" },
  ]);
  await user.click(radio);
  expect(radio).toBeChecked();
  await user.click(
    screen.getByRole("button", { name: "Use selected dataset" }),
  );
  expect(onConfirm).toHaveBeenCalledWith(
    expect.objectContaining({ id: "second" }),
  );

  const { getData } = mockDataView.mock.lastCall[0];
  let filtered: { id: string }[] = [];
  await act(async () => {
    filtered = await getData({
      search: "shared",
      filters: [{ id: "uploaded_by", value: "Alex" }],
      sort: [{ id: "example_count", desc: false }],
      page: 1,
      resultsPerPage: 1,
    });
  });
  expect(filtered.map((row) => row.id)).toEqual(["second"]);
  await act(async () => {
    filtered = await getData({
      search: "shared",
      filters: [{ id: "uploaded_by", value: "Alex" }],
      sort: [{ id: "example_count", desc: false }],
      page: 2,
      resultsPerPage: 1,
    });
  });
  expect(filtered.map((row) => row.id)).toEqual(["first"]);
  await act(async () => {
    filtered = await getData({
      filters: [{ id: "uploaded_by", value: "Sam" }],
    });
  });
  expect(filtered.map((row) => row.id)).toEqual(["third"]);
  await act(async () => {
    filtered = await getData({
      filters: [{ id: "uploaded_by", value: "mine" }],
    });
  });
  expect(filtered.map((row) => row.id)).toEqual(["first", "second"]);
  await act(async () => {
    filtered = await getData({
      sort: [{ id: "updated_at", desc: false }],
    });
  });
  expect(filtered.map((row) => row.id)).toEqual(["third", "first", "second"]);
});

it("uses a secondary button to download the dataset template", async () => {
  const clickLink = jest
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation();
  try {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <OdysseyProvider>
          <DatasetPicker
            onClose={jest.fn()}
            onConfirm={jest.fn()}
          />
        </OdysseyProvider>
      </QueryClientProvider>,
    );

    const download = await screen.findByRole("button", {
      name: "Download template",
    });
    const upload = screen.getByRole("button", { name: "Upload dataset" });
    expect(download.className).toBe(upload.className);
    await userEvent.click(download);
    expect(clickLink).toHaveBeenCalledTimes(1);
    const link = document.querySelector<HTMLAnchorElement>("a[download]");
    expect(link).toHaveAttribute("href", "/templates/golden-dataset.csv");
    expect(link).toHaveAttribute("download", "golden-dataset.csv");
  } finally {
    clickLink.mockRestore();
  }
});

it("refreshes the dataset table with the saved dataset after uploading", async () => {
  const user = userEvent.setup();
  const queryClient = new QueryClient();
  render(
    <QueryClientProvider client={queryClient}>
      <OdysseyProvider>
        <DatasetPicker
          onClose={jest.fn()}
          onConfirm={jest.fn()}
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );

  await user.click(
    await screen.findByRole("button", { name: "Upload dataset" }),
  );
  mockListDatasets.mockResolvedValueOnce([
    { id: "new-dataset", name: "Saved dataset", example_count: 2 },
  ]);
  await user.click(
    screen.getByRole("button", { name: "Save uploaded dataset" }),
  );

  expect(await screen.findByText("Saved dataset")).toBeVisible();
  expect(mockListDatasets).toHaveBeenCalledTimes(2);
});
