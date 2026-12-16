import { forwardRef, useImperativeHandle } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NewExperiment } from "./NewExperiment";
import { StudioApiError } from "@/lib/apiClient";

const mockPush = jest.fn();
const mockRunRouting = jest.fn();
const mockConnectProps = jest.fn();
const mockMarkDisconnected = jest.fn();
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
jest.mock("@/features/connections/components/connect-okta-resources", () => ({
  ConnectOktaResources: forwardRef(function MockConnect(
    props: { autoConnect?: boolean },
    ref,
  ) {
    useImperativeHandle(ref, () => ({
      markDisconnected: mockMarkDisconnected,
    }));
    mockConnectProps(props);
    return <button>Mock connect</button>;
  }),
}));

const needsConnection = () =>
  new StudioApiError(
    428,
    "Precondition Required",
    new Response(null, { status: 428 }),
  );
const CONNECTION_MESSAGE = /please log in and try again./;

beforeEach(() => {
  localStorage.clear();
  mockPush.mockClear();
  mockRunRouting.mockReset();
  mockConnectProps.mockReset();
  mockMarkDisconnected.mockReset();
});

function renderForm() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <NewExperiment />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
}

async function startExperiment() {
  const user = userEvent.setup();
  renderForm();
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
  return user;
}

it("auto-connects on an untouched form, like the other eval pages", () => {
  renderForm();

  expect(screen.getByRole("button", { name: "Mock connect" })).toBeVisible();
  expect(mockConnectProps).toHaveBeenLastCalledWith(
    expect.objectContaining({ autoConnect: true }),
  );
});

it("stops auto-connecting once the user has edited the form", async () => {
  const user = userEvent.setup();
  renderForm();

  await user.click(screen.getByRole("button", { name: "Choose dataset" }));

  // Connecting reloads the page, which would lose the selection.
  expect(mockConnectProps).toHaveBeenLastCalledWith(
    expect.objectContaining({ autoConnect: false }),
  );
});

it("on a 428, shows the callout and flips the header back to Connect, without leaving the page", async () => {
  mockRunRouting.mockRejectedValueOnce(needsConnection());

  await startExperiment();

  expect(await screen.findByRole("alert")).toHaveTextContent(
    CONNECTION_MESSAGE,
  );
  expect(mockMarkDisconnected).toHaveBeenCalledTimes(1);
  // One connect control only, and it does not redirect over the filled form.
  expect(screen.getAllByRole("button", { name: "Mock connect" })).toHaveLength(
    1,
  );
  expect(mockConnectProps).toHaveBeenLastCalledWith(
    expect.objectContaining({ autoConnect: false }),
  );
  expect(mockRunRouting).toHaveBeenCalledTimes(1);
  expect(mockPush).not.toHaveBeenCalled();
});

it("lets the user start again after connecting", async () => {
  mockRunRouting
    .mockRejectedValueOnce(needsConnection())
    .mockResolvedValueOnce({ eval_id: "eval-1" });

  const user = await startExperiment();
  await screen.findByRole("alert");

  await user.click(
    screen.getByRole("button", { name: "Start the experiment" }),
  );

  await waitFor(() =>
    expect(mockPush).toHaveBeenCalledWith("/datasets/dataset-1/experiments"),
  );
});

it("does not mark the session disconnected for non-connection errors", async () => {
  mockRunRouting.mockRejectedValueOnce(
    new StudioApiError(403, "Forbidden", new Response(null, { status: 403 })),
  );

  await startExperiment();

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "You do not have permission to start this experiment.",
  );
  expect(mockMarkDisconnected).not.toHaveBeenCalled();
});
