import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NewExperiment } from "./NewExperiment";

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));
// The skills list and the dataset's expected names feed the suggestion; answer both so the
// agents block settles (it shows a skeleton while either is loading).
jest.mock("@/lib/apiClient", () => ({
  StudioApiError: jest.requireActual("@/lib/apiClient").StudioApiError,
  apiClient: {
    eval: {
      useListDatasets: () => ({ data: [] }),
      useExperimentConfiguration: () => ({}),
      useRunStatus: () => ({}),
      useExpectedSkills: () => ({ data: undefined, isLoading: false }),
    },
    skills: { useList: () => ({ data: [], isLoading: false }) },
  },
}));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isSuperAdmin: false,
    hasOwnership: () => true,
    canUsePolicy: () => true,
  }),
}));
// The coworker skills are offered once a dataset is chosen, so the stub picks one on request.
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
      <button
        onClick={() =>
          onConfirm({
            agents: selection.agents.length
              ? []
              : [
                  { skill_id: "one", skill_name: "Agent one" },
                  { skill_id: "two", skill_name: "Agent two" },
                ],
            allActive: false,
          })
        }
      >
        {selection.agents.length ? "Update existing agents" : "Choose agents"}
      </button>
      <button
        onClick={() =>
          onConfirm({
            agents: [{ skill_id: "active-one", skill_name: "Active agent" }],
            allActive: true,
          })
        }
      >
        Choose all active agents
      </button>
    </>
  ),
}));

it("shows selected agents in a read-only multi-select and returns to Select when cleared", async () => {
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <NewExperiment />
      </OdysseyProvider>
    </QueryClientProvider>,
  );

  await user.click(screen.getByRole("button", { name: "Choose dataset" }));
  const select = await screen.findByRole("button", {
    name: "Select coworker skills",
  });
  expect(getComputedStyle(select.parentElement!).display).toBe("flex");
  expect(getComputedStyle(select).marginLeft).not.toBe("auto");
  await user.click(
    await screen.findByRole("button", { name: "Select coworker skills" }),
  );
  await user.click(screen.getByRole("button", { name: "Choose agents" }));
  const agents = screen.getByRole("combobox", {
    name: "Coworker skills",
  });
  expect(agents).toHaveTextContent("Agent one");
  expect(agents).toHaveTextContent("Agent two");
  await user.click(agents);
  expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  await user.click(
    screen.getByRole("button", { name: "Edit coworker skills" }),
  );
  expect(
    screen.getByRole("button", { name: "Update existing agents" }),
  ).toBeVisible();
  await user.click(
    screen.getByRole("button", { name: "Update existing agents" }),
  );
  expect(
    screen.queryByRole("combobox", { name: "Coworker skills" }),
  ).not.toBeInTheDocument();
  expect(
    screen.getByRole("button", { name: "Select coworker skills" }),
  ).toBeVisible();
});

it("shows the resolved agent names, not a placeholder sentence, when all active agents are selected", async () => {
  const user = userEvent.setup();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <NewExperiment />
      </OdysseyProvider>
    </QueryClientProvider>,
  );

  await user.click(screen.getByRole("button", { name: "Choose dataset" }));
  await user.click(
    await screen.findByRole("button", { name: "Select coworker skills" }),
  );
  await user.click(
    screen.getByRole("button", { name: "Choose all active agents" }),
  );
  const agents = screen.getByRole("combobox", {
    name: "Coworker skills",
  });
  expect(agents).toHaveTextContent("Active agent");
});
