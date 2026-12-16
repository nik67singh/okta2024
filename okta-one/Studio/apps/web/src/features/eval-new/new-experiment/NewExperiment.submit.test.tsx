import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NewExperiment } from "./NewExperiment";
import { StudioApiError } from "@/lib/apiClient";

const mockPush = jest.fn();
const mockRunRouting = jest.fn();
jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  useSearchParams: () => new URLSearchParams(),
}));
jest.mock("@/lib/apiClient", () => ({
  StudioApiError: jest.requireActual("@/lib/apiClient").StudioApiError,
  apiClient: {
    eval: {
      runRouting: (...args: unknown[]) => mockRunRouting(...args),
      useListDatasets: () => ({ data: [] }),
      useExperimentConfiguration: () => ({}),
      useRunStatus: () => ({}),
      useExpectedSkills: () => ({ data: undefined }),
    },
    skills: { useList: () => ({ data: [] }) },
  },
}));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isSuperAdmin: false,
    hasOwnership: () => true,
    canUsePolicy: () => true,
  }),
}));
jest.mock("./DatasetSelection", () => ({
  DatasetSelection: ({
    onChange,
  }: {
    onChange: (dataset: { id: string }) => void;
  }) => (
    <button onClick={() => onChange({ id: "dataset-1" })}>
      Choose dataset
    </button>
  ),
}));
jest.mock("./AgentPicker", () => ({
  AgentPicker: ({
    onConfirm,
  }: {
    onConfirm: (value: {
      agents: { skill_id: string; skill_name: string }[];
      allActive: boolean;
    }) => void;
  }) => (
    <button
      onClick={() =>
        onConfirm({
          agents: [{ skill_id: "agent-1", skill_name: "Agent one" }],
          allActive: false,
        })
      }
    >
      Choose agent
    </button>
  ),
}));

beforeEach(() => {
  localStorage.clear();
  mockPush.mockClear();
  mockRunRouting.mockReset();
});

it("starts once all required fields are selected, shows progress and navigates to the run", async () => {
  const user = userEvent.setup();
  let resolveRun!: (value: { eval_id: string }) => void;
  mockRunRouting.mockReturnValue(
    new Promise((resolve) => {
      resolveRun = resolve;
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <NewExperiment />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  const start = screen.getByRole("button", { name: "Start the experiment" });
  expect(start).toHaveAttribute("aria-disabled", "true");
  await user.type(
    screen.getByRole("textbox", { name: /Description/ }),
    "Support regression",
  );
  await user.click(screen.getByRole("button", { name: "Choose dataset" }));
  await user.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  await user.click(screen.getByRole("button", { name: "Choose agent" }));
  await user.click(
    screen.getByRole("combobox", { name: "Evaluation metrics" }),
  );
  await user.click(
    screen.getByRole("option", {
      name: "Routing accuracy, answer correctness, and hallucination",
    }),
  );
  expect(start).not.toHaveAttribute("aria-disabled", "true");
  await user.click(start);
  expect(mockRunRouting).toHaveBeenCalledWith({
    dataset_id: "dataset-1",
    skill_ids: ["agent-1"],
    eval_type: "routing_quality",
    all_active: false,
    description: "Support regression",
  });
  expect(screen.getByRole("status")).toHaveTextContent(
    "Starting the experiment. Please wait.",
  );
  expect(start).toHaveAttribute("aria-disabled", "true");
  resolveRun({ eval_id: "eval-1" });
  expect(
    screen.queryByRole("link", { name: "Cancel" }),
  ).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Cancel" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  expect(
    await screen.findByText("Starting the experiment. Please wait."),
  ).toBeVisible();
  expect(mockPush).toHaveBeenCalledWith("/datasets/dataset-1/experiments");
});

it("dismisses permission errors and clears them when retrying successfully", async () => {
  const user = userEvent.setup();
  const forbidden = new StudioApiError(
    403,
    "Forbidden",
    new Response(null, { status: 403 }),
  );
  mockRunRouting
    .mockRejectedValueOnce(forbidden)
    .mockRejectedValueOnce(forbidden)
    .mockResolvedValueOnce({ eval_id: "retry-run" });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <NewExperiment />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  const description = screen.getByRole("textbox", { name: /Description/ });
  await user.type(description, "Keep this description after failure");
  await user.click(screen.getByRole("button", { name: "Choose dataset" }));
  await user.click(
    screen.getByRole("button", { name: "Select coworker skills" }),
  );
  await user.click(screen.getByRole("button", { name: "Choose agent" }));
  await user.click(
    screen.getByRole("combobox", { name: "Evaluation metrics" }),
  );
  await user.click(
    screen.getByRole("option", {
      name: "Routing accuracy, answer correctness, and hallucination",
    }),
  );
  await user.click(
    screen.getByRole("button", { name: "Start the experiment" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "You do not have permission to start this experiment.",
  );
  expect(screen.getByRole("alert")).toContainElement(
    screen.getByRole("link", { name: /refresh.*permissions/i }),
  );
  expect(
    screen.getByRole("button", { name: "Start the experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
  expect(mockPush).not.toHaveBeenCalled();
  expect(description).toHaveValue("Keep this description after failure");
  const dismiss = screen.getByRole("button", {
    name: "Dismiss experiment error",
  });
  act(() => dismiss.focus());
  await user.keyboard("{Enter}");
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(description).toHaveValue("Keep this description after failure");
  expect(
    screen.queryByRole("link", { name: /refresh.*permissions/i }),
  ).not.toBeInTheDocument();
  const start = screen.getByRole("button", { name: "Start the experiment" });
  await user.click(start);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "You do not have permission to start this experiment.",
  );
  await user.click(start);
  await waitFor(() =>
    expect(mockPush).toHaveBeenCalledWith("/datasets/dataset-1/experiments"),
  );
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});
