import { act, render } from "@testing-library/react";
import { DatasetExperiments } from "./DatasetExperiments";
import type { ListingTableConfig } from "@/components/common/listing/types";
import type { EvalDataset } from "@/lib/apiClient";
import {
  ACTIVE_EXPERIMENT_STORAGE_KEY,
  persistActiveExperiment,
} from "@/features/eval-new/shared/active-experiment-storage";
jest.mock("@okta/odyssey-react-mui", () => ({
  ...jest.requireActual("@okta/odyssey-react-mui"),
  Status: ({ label, severity }: { label: string; severity: string }) => (
    <span data-severity={severity}>{label}</span>
  ),
}));
jest.mock("./UploadDatasetDialog", () => ({ UploadDatasetDialog: () => null }));
jest.mock("@tanstack/react-query", () => ({
  ...jest.requireActual("@tanstack/react-query"),
  useQueryClient: () => ({ getQueryData: jest.fn() }),
}));
let mockSearchParams = new URLSearchParams();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ replace: jest.fn() }),
  usePathname: () => "/datasets",
  useSearchParams: () => mockSearchParams,
}));

const mockList = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: {
      useListDatasets: (...args: unknown[]) => mockList(...args),
    },
  },
}));
const mockCanUsePolicy = jest.fn(() => true);
const mockCapability = jest.fn(() => ({
  isLoading: false,
  isSuperAdmin: false,
  hasOwnership: () => false,
  canUsePolicy: mockCanUsePolicy,
  access: { email: "alex@okta.com" },
}));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    ...mockCapability(),
    canUsePolicy: mockCanUsePolicy,
  }),
}));
jest.mock("@/features/connections/components/connect-okta-resources", () => ({
  ConnectOktaResources: (props: { autoConnect?: boolean }) => (
    <button data-auto-connect={String(props.autoConnect ?? true)}>
      Mock connect
    </button>
  ),
}));
let mockConfig: ListingTableConfig<EvalDataset>;
jest.mock("@/components/common/listing", () => ({
  ListingPageTemplate: (config: typeof mockConfig) => {
    mockConfig = config;
    return null;
  },
}));

beforeEach(() => {
  mockSearchParams = new URLSearchParams();
  mockCanUsePolicy.mockReturnValue(true);
  window.localStorage.removeItem(ACTIVE_EXPERIMENT_STORAGE_KEY);
  mockCapability.mockReturnValue({
    isLoading: false,
    isSuperAdmin: false,
    hasOwnership: () => false,
    canUsePolicy: mockCanUsePolicy,
    access: { email: "alex@okta.com" },
  });
  mockList.mockReturnValue({
    data: [
      {
        id: "support",
        name: "Support",
        description: "Help desk",
        example_count: 0,
        experiment_count: 0,
      },
      { id: "hr", name: "HR", session_count: 2 },
    ],
    refetch: jest.fn(),
  });
});

it("keeps table rows stable when only request state changes", () => {
  const view = render(<DatasetExperiments />);
  if (mockConfig.source.type !== "data") throw new Error("Expected data");
  const rows = mockConfig.source.rows;
  const response = mockList.mock.results.at(-1)?.value;
  mockList.mockReturnValue({ ...response, isFetching: true });
  view.rerender(<DatasetExperiments />);
  if (mockConfig.source.type !== "data") throw new Error("Expected data");
  expect(mockConfig.source.rows).toBe(rows);
  expect(mockList.mock.calls.at(-1)?.[1].refetchInterval).toBeUndefined();
});

it("retains expansion when an active run can be inspected", () => {
  mockList.mockReturnValue({
    data: [
      { id: "support", name: "Support", active_run: { eval_id: "eval-1" } },
    ],
  });
  render(<DatasetExperiments />);
  expect(mockConfig.renderDetailPanel).toEqual(expect.any(Function));
  expect(mockConfig).toMatchObject({
    title: "Dataset and experiments",
    description:
      "Chat with coworker skills in a routing environment or run eval to improve coworker skill quality",
    notice: expect.anything(),
  });
  expect(
    mockConfig.renderDetailPanel?.({ id: "idle", name: "Idle" }),
  ).not.toBeNull();
});

it("never threads one dataset's active run into another dataset's row controls (BTGAI-3800)", () => {
  mockList.mockReturnValue({
    data: [
      { id: "running", name: "Running", active_run: { eval_id: "eval-1" } },
      { id: "idle", name: "Idle" },
    ],
  });
  render(<DatasetExperiments />);
  const idleRow = { id: "idle", name: "Idle" };
  // Each row's detail panel/action button derives its own lock state from
  // its own dataset — there is no longer a prop that lets one dataset's
  // active run disable another dataset's controls.
  expect(mockConfig.renderDetailPanel?.(idleRow)?.props).not.toHaveProperty(
    "isAnyRunActive",
  );
  expect(mockConfig.rowActionButtons?.(idleRow)?.props).not.toHaveProperty(
    "isAnyRunActive",
  );
});

it("configures API datasets, sentence-case labels, search, and pagination", () => {
  render(<DatasetExperiments />);
  expect(mockConfig.renderDetailPanel).toEqual(expect.any(Function));
  expect(mockConfig.columns.map((column) => column.header)).toEqual([
    "Dataset / Experiment",
    "Questions",
    "Experiments",
    "Last run",
    "Run by",
    "Uploaded by",
    "Uploaded on",
  ]);
  expect(mockConfig.columns.map((column) => column.sortLabel)).toEqual([
    "dataset",
    "questions",
    "experiments",
    "last run",
    "run by",
    "uploaded by",
    "uploaded on",
  ]);
  if (mockConfig.source.type !== "data")
    throw new Error("Expected sample data");
  expect(mockConfig.source.rows).toHaveLength(2);
  const row = mockConfig.source.rows[0];
  expect(mockConfig.getRowId(row)).toBe("support");
  expect(mockConfig.search?.matcher?.(row, "SUPPORT")).toBe(true);
  expect(mockConfig.search?.matcher?.(row, "unmatched")).toBe(false);
  expect(mockConfig.search?.matcher?.(row, " HELP ")).toBe(true);
  expect(mockList).toHaveBeenCalledWith(
    { all: true },
    expect.objectContaining({ staleTime: 30_000, structuralSharing: true }),
  );
  expect(mockConfig.pagination?.pageSize).toBe(10);
});

it("keeps expansion available for both active and idle datasets", () => {
  mockList.mockReturnValue({
    data: [{ id: "running", active_run: { eval_id: "eval-1" } }],
  });
  render(<DatasetExperiments />);
  expect(mockConfig.renderDetailPanel?.({ id: "idle" })).not.toBeNull();
  expect(
    mockConfig.renderDetailPanel?.({
      id: "running",
      active_run: { eval_id: "run" },
    }),
  ).not.toBeNull();
  expect(mockConfig.columns.map((column) => column.id)).toEqual([
    "name",
    "questions",
    "experiments",
    "lastRun",
    "runBy",
    "uploadedBy",
    "uploadedOn",
  ]);
  expect(
    Array.isArray(mockConfig.filters) &&
      mockConfig.filters.map((filter) => filter.id),
  ).toEqual(["runBy", "uploadedBy"]);
  expect(
    mockConfig.columns
      .find((column) => column.id === "questions")
      ?.accessor?.({ id: "empty", example_count: 0 }),
  ).toBe(0);
});

it("gives the name and description column room without stretching every column", () => {
  render(<DatasetExperiments />);
  for (const column of mockConfig.columns) {
    expect(column).toMatchObject(
      column.id === "name"
        ? { width: 260, minSize: 240, grow: 1 }
        : { width: 140, minSize: 140, grow: false },
    );
  }
});

it("sorts last run chronologically without falling back to uploaded_at", () => {
  render(<DatasetExperiments />);
  const column = mockConfig.columns.find((column) => column.id === "lastRun")!;
  expect(
    column.sortValue?.({ id: "one", last_run_at: "2026-09-24T12:00:00Z" }),
  ).toBe(Date.parse("2026-09-24T12:00:00Z"));
  expect(
    column.sortValue?.({ id: "two", uploaded_at: "2026-09-24T12:00:00Z" }),
  ).toBeUndefined();
  expect(
    column.sortValue?.({ id: "three", last_run_at: "invalid" }),
  ).toBeUndefined();
});

it("filters by runner and uploader", () => {
  render(<DatasetExperiments />);
  if (!Array.isArray(mockConfig.filters)) throw new Error("Expected filters");
  const runBy = mockConfig.filters.find((filter) => filter.id === "runBy");
  const uploadedBy = mockConfig.filters.find(
    (filter) => filter.id === "uploadedBy",
  );
  const completed = {
    id: "scored",
    last_run_by: "alex@okta.com",
    uploaded_by: "other@okta.com",
    experiments: [
      {
        eval_id: "eval-1",
        status: "completed",
        metrics: {
          routing_accuracy: 1,
          correctness: 1,
          hallucination: 1,
        },
      },
    ],
    my_latest_experiment: {
      eval_id: "eval-1",
      status: "completed",
      metrics: {
        routing_accuracy: 1,
        correctness: 1,
        hallucination: 1,
      },
    },
  };
  expect(runBy?.matcher?.(completed, "mine")).toBe(true);
  expect(uploadedBy?.matcher?.(completed, "mine")).toBe(false);
  expect(uploadedBy?.matcher?.(completed, "other@okta.com")).toBe(true);
});

it("offers only a mine-only runBy/uploadedBy filter, not a per-user roster", () => {
  mockList.mockReturnValue({
    data: [
      {
        id: "support",
        last_run_by: "alex@okta.com",
        uploaded_by: "sam@okta.com",
      },
      {
        id: "hr",
        last_run_by: "jordan@okta.com",
        uploaded_by: "taylor@okta.com",
      },
    ],
  });
  render(<DatasetExperiments />);
  if (!Array.isArray(mockConfig.filters)) throw new Error("Expected filters");
  const runBy = mockConfig.filters.find((filter) => filter.id === "runBy");
  const uploadedBy = mockConfig.filters.find(
    (filter) => filter.id === "uploadedBy",
  );
  expect(runBy?.options).toEqual([{ value: "mine", label: "My runs" }]);
  expect(uploadedBy?.options).toEqual([
    { value: "mine", label: "My datasets" },
  ]);
});

it("shows no status for a dataset: it has no status column or filter (BTGAI-3771)", () => {
  render(<DatasetExperiments />);
  if (!Array.isArray(mockConfig.filters)) throw new Error("Expected filters");
  expect(mockConfig.columns.map((column) => column.id)).not.toContain("status");
  expect(mockConfig.filters.map((filter) => filter.id)).not.toContain("status");
});

it("keeps the toolbar New experiment button enabled while another dataset has an active run (BTGAI-3800)", () => {
  // The toolbar button has no dataset selected yet (the user picks one on
  // the next screen, which gates correctly on that specific dataset) — a
  // run on some other dataset must not block getting there.
  mockCapability.mockReturnValue({
    isLoading: false,
    isSuperAdmin: true,
    hasOwnership: () => true,
    canUsePolicy: mockCanUsePolicy,
    access: { email: "alex@okta.com" },
  });
  mockList.mockReturnValue({
    data: [{ id: "support", active_run: { eval_id: "eval-1" } }],
  });
  render(<DatasetExperiments />);
  const toolbar = render(<>{mockConfig.toolbarActions}</>);
  expect(
    toolbar.getByRole("button", { name: "New experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("keeps the toolbar New experiment button enabled when no run is active", () => {
  mockCapability.mockReturnValue({
    isLoading: false,
    isSuperAdmin: true,
    hasOwnership: () => true,
    canUsePolicy: mockCanUsePolicy,
    access: { email: "alex@okta.com" },
  });
  mockList.mockReturnValue({
    data: [{ id: "support" }],
  });
  render(<DatasetExperiments />);
  const toolbar = render(<>{mockConfig.toolbarActions}</>);
  expect(
    toolbar.getByRole("button", { name: "New experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("disables New experiment without run permission even when upload is allowed", () => {
  mockCanUsePolicy.mockImplementation((policy) => policy === "dataset:upload");
  render(<DatasetExperiments />);
  const toolbar = render(<>{mockConfig.toolbarActions}</>);
  expect(
    toolbar.getByRole("button", { name: "New experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(
    toolbar.getByRole("button", { name: "Upload dataset" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("leaves the toolbar New experiment button unaffected by another dataset's locally-stored run (BTGAI-3800)", () => {
  mockCapability.mockReturnValue({
    isLoading: false,
    isSuperAdmin: true,
    hasOwnership: () => true,
    canUsePolicy: mockCanUsePolicy,
    access: { email: "alex@okta.com" },
  });
  mockList.mockReturnValue({ data: [{ id: "support" }, { id: "hr" }] });
  const view = render(<DatasetExperiments />);
  const toolbar = render(<>{mockConfig.toolbarActions}</>);
  expect(
    toolbar.getByRole("button", { name: "New experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");

  act(() => {
    persistActiveExperiment("eval-just-started", "hr");
  });
  view.rerender(<DatasetExperiments />);
  toolbar.rerender(<>{mockConfig.toolbarActions}</>);
  expect(
    toolbar.getByRole("button", { name: "New experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("passes query failures and retry through the shared table", () => {
  const error = new Error("unavailable");
  const refetch = jest.fn();
  mockList.mockReturnValue({ isError: true, error, refetch });
  render(<DatasetExperiments />);
  expect(mockConfig.source).toMatchObject({
    error,
    onRefresh: refetch,
    rows: [],
  });
});

it("connects Okta One Agents when the datasets page opens", () => {
  render(<DatasetExperiments />);
  const toolbar = render(<>{mockConfig.toolbarActions}</>);
  // Auto-connect is on while the upload dialog is closed.
  expect(toolbar.getByRole("button", { name: "Mock connect" })).toHaveAttribute(
    "data-auto-connect",
    "true",
  );
});

it("does not auto-connect while the upload dialog is open", () => {
  // The redirect would discard the dialog's selected file and fields.
  const view = render(<DatasetExperiments />);
  const toolbar = render(<>{mockConfig.toolbarActions}</>);

  act(() => {
    toolbar.getByRole("button", { name: "Upload dataset" }).click();
  });
  view.rerender(<DatasetExperiments />);
  toolbar.rerender(<>{mockConfig.toolbarActions}</>);

  expect(toolbar.getByRole("button", { name: "Mock connect" })).toHaveAttribute(
    "data-auto-connect",
    "false",
  );
});
