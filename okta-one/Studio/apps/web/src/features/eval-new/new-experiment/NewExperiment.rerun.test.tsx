import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NewExperiment } from "./NewExperiment";
jest.mock("./DatasetSelection", () => ({ DatasetSelection: () => null }));
jest.mock("./AgentPicker", () => ({
  AgentPicker: ({
    selection,
    onConfirm,
  }: {
    selection: { agents: { skill_id: string; skill_name: string }[] };
    onConfirm: (value: {
      agents: { skill_id: string; skill_name: string }[];
      allActive: boolean;
    }) => void;
  }) => (
    <>
      <span>
        {selection.agents.map((agent) => agent.skill_name).join(", ")}
      </span>
      <button
        onClick={() =>
          onConfirm({
            agents: [{ skill_id: "replacement", skill_name: "Replacement" }],
            allActive: false,
          })
        }
      >
        Use replacement
      </button>
      <button onClick={() => onConfirm({ agents: [], allActive: false })}>
        Clear agents
      </button>
    </>
  ),
}));
const mockPush = jest.fn();
const mockRerun = jest.fn();
const mockFresh = jest.fn();
const mockConfig = jest.fn();
const mockDatasets = jest.fn();
const mockRefresh = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () =>
    new URLSearchParams("datasetId=dataset&rerunEvalId=original"),
}));
let mockIsSuperAdmin = true;
let mockOwns = (_entityType: string, _entityId: string) => true;
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isSuperAdmin: mockIsSuperAdmin,
    hasOwnership: () => false,
    owns: (entityType: string, entityId: string) =>
      mockOwns(entityType, entityId),
    canUsePolicy: () => true,
  }),
}));
jest.mock("@/lib/apiClient", () => ({
  StudioApiError: jest.requireActual("@/lib/apiClient").StudioApiError,
  apiClient: {
    eval: {
      useExperimentConfiguration: () => mockConfig(),
      useRunStatus: () => ({}),
      useExpectedSkills: () => ({ data: undefined }),
      useListDatasets: () => mockDatasets(),
      rerun: (...args: unknown[]) => mockRerun(...args),
      runRouting: (...args: unknown[]) => mockFresh(...args),
    },
    skills: { useList: () => ({ data: [] }) },
  },
}));
beforeEach(() => {
  jest.clearAllMocks();
  localStorage.clear();
  mockIsSuperAdmin = true;
  mockOwns = () => true;
  mockConfig.mockReturnValue({
    data: {
      dataset_id: "dataset",
      eval_type: "routing_quality",
      skill_ids: ["agent"],
      skill_names: ["Support"],
    },
    refetch: mockRefresh,
  });
  mockDatasets.mockReturnValue({
    data: [
      { id: "dataset", name: "Golden" },
      { id: "other", active_run: { eval_id: "other-run" } },
    ],
    refetch: mockRefresh,
  });
});
function setup() {
  const client = new QueryClient();
  const view = render(
    <QueryClientProvider client={client}>
      <OdysseyProvider>
        <NewExperiment />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  return { ...view, client };
}
it("prefills the normal form, locks the dataset and creates a fresh run only on Start", async () => {
  mockFresh.mockResolvedValue({ eval_id: "new" });
  setup();
  expect(
    screen.getByRole("combobox", { name: "Coworker skills" }),
  ).toHaveTextContent("Support");
  expect(screen.getByRole("textbox", { name: "Dataset" })).toHaveAttribute(
    "readonly",
  );
  expect(
    screen.queryByRole("button", { name: "Select coworker skills" }),
  ).not.toBeInTheDocument();
  expect(mockRerun).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Start the experiment" }));
  await waitFor(() =>
    expect(mockPush).toHaveBeenCalledWith("/datasets/dataset/experiments"),
  );
  expect(mockRerun).not.toHaveBeenCalled();
  expect(mockFresh).toHaveBeenCalledWith({
    dataset_id: "dataset",
    eval_type: "routing_quality",
    all_active: false,
    skill_ids: ["agent"],
  });
});
it("submits edited agents and preserves edits on configuration refresh", async () => {
  mockFresh.mockResolvedValue({ eval_id: "edited" });
  const view = setup();
  fireEvent.click(screen.getByRole("button", { name: "Edit coworker skills" }));
  fireEvent.click(screen.getByRole("button", { name: "Use replacement" }));
  mockConfig.mockReturnValue({
    data: {
      dataset_id: "dataset",
      eval_type: "routing_quality",
      skill_ids: ["refreshed-agent"],
      skill_names: ["Refreshed agent"],
    },
    refetch: mockRefresh,
  });
  view.rerender(
    <QueryClientProvider client={view.client}>
      <OdysseyProvider>
        <NewExperiment />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  expect(
    screen.getByRole("combobox", { name: "Coworker skills" }),
  ).toHaveTextContent("Replacement");
  expect(
    screen.queryByRole("button", { name: "Update dataset" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Start the experiment" }));
  await waitFor(() =>
    expect(mockFresh).toHaveBeenCalledWith({
      dataset_id: "dataset",
      eval_type: "routing_quality",
      all_active: false,
      skill_ids: ["replacement"],
    }),
  );
});
it("requires agents after clearing the prefilled selection", () => {
  setup();
  fireEvent.click(screen.getByRole("button", { name: "Edit coworker skills" }));
  fireEvent.click(screen.getByRole("button", { name: "Clear agents" }));
  expect(
    screen.getByRole("button", { name: "Start the experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
});
it("blocks a non-owner rerun even when the eval_run:run policy allows it", () => {
  mockIsSuperAdmin = false;
  mockOwns = () => false;
  setup();
  expect(
    screen.getByRole("button", { name: "Start the experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
  expect(mockRerun).not.toHaveBeenCalled();
});
it("allows a non-owner rerun when they own at least one source skill", async () => {
  mockIsSuperAdmin = false;
  mockOwns = (_entityType, entityId) => entityId === "agent";
  mockFresh.mockResolvedValue({ eval_id: "new" });
  setup();
  fireEvent.click(screen.getByRole("button", { name: "Start the experiment" }));
  await waitFor(() =>
    expect(mockPush).toHaveBeenCalledWith("/datasets/dataset/experiments"),
  );
});
it.each(["missing", "mismatch", "loading", "error", "locked"])(
  "blocks unsafe rerun: %s",
  (state) => {
    if (state === "locked")
      mockDatasets.mockReturnValue({
        data: [{ id: "dataset", active_run: { eval_id: "running" } }],
      });
    else
      mockConfig.mockReturnValue({
        data: state === "mismatch" ? { dataset_id: "different" } : undefined,
        isPending: state === "loading",
        isError: state === "error",
        refetch: mockRefresh,
      });
    setup();
    expect(
      screen.getByRole("button", { name: "Start the experiment" }),
    ).toHaveAttribute("aria-disabled", "true");
    expect(mockRerun).not.toHaveBeenCalled();
    if (state === "error") {
      fireEvent.click(screen.getByRole("button", { name: "Retry" }));
      expect(mockRefresh).toHaveBeenCalled();
    }
  },
);
