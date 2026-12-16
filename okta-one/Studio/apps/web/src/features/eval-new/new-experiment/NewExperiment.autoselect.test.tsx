import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NewExperiment } from "./NewExperiment";

// BTGAI-3472: the agents a dataset names are selected as a starting point; the user stays free to
// change them, and a banner lists expected agents that are not selected.
// Editing the selection goes through the drawer table, which renders several times per step. These
// tests take about 5s alone but 10-15s beside the others, close to the 20s default under load.
const DRAWER_TEST_TIMEOUT = 60_000;
const mockRunRouting = jest.fn();
let mockExpected: {
  data?: { skill_names: string[] };
  isError?: boolean;
  isLoading?: boolean;
  isFetching?: boolean;
} = {};
const payroll = {
  skill_id: "payroll",
  skill_name: "Payroll",
  status: "active",
  category_display_name: "HR",
};
const payrollClone = {
  skill_id: "payroll-clone",
  skill_name: "Payroll-clone",
  status: "draft",
  source_skill_id: "payroll",
  category_display_name: "HR",
};
const benefits = {
  skill_id: "benefits",
  skill_name: "Benefits",
  status: "active",
  category_display_name: "People",
};
let mockSkills = [payroll, payrollClone, benefits];

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push: jest.fn() }),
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
      useExpectedSkills: (datasetId?: string) => ({
        isFetching: false,
        isLoading: false,
        ...(datasetId ? mockExpected : {}),
      }),
    },
    skills: { useList: () => ({ data: mockSkills, isLoading: false }) },
  },
}));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({
    isSuperAdmin: false,
    owns: () => true,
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
    <>
      <button onClick={() => onChange({ id: "dataset-1" })}>
        Choose first
      </button>
      <button onClick={() => onChange({ id: "dataset-2" })}>
        Choose second
      </button>
    </>
  ),
}));

beforeEach(() => {
  localStorage.clear();
  mockRunRouting.mockReset();
  mockExpected = {};
  mockSkills = [payroll, payrollClone, benefits];
});

function renderForm() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <OdysseyProvider>
        <NewExperiment />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
}

const agentsField = () =>
  screen.getByRole("combobox", { name: /^Coworker skills/ });

it("selects the agents the dataset names, with their category, once a dataset is chosen", async () => {
  const user = userEvent.setup();
  mockExpected = { data: { skill_names: ["Payroll-clone", "Benefits"] } };
  renderForm();
  expect(
    screen.queryByRole("combobox", { name: /^Coworker skills/ }),
  ).toBeNull();

  await user.click(screen.getByRole("button", { name: "Choose first" }));

  const field = agentsField();
  expect(field).toHaveTextContent("Payroll-clone · HR");
  expect(field).toHaveTextContent("Benefits · People");
  expect(
    screen.getByText(/Coworker skills in the dataset are selected by default/),
  ).toBeVisible();
  expect(screen.queryByText(/not selected:/)).toBeNull();
});

it("lists expected agents that cannot be found, and still lets the user start", async () => {
  const user = userEvent.setup();
  mockExpected = { data: { skill_names: ["Payroll", "Unknown agent"] } };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));

  expect(
    screen.getByText(
      "The dataset names coworker skills that are not selected: Unknown agent.",
    ),
  ).toBeVisible();
  await user.click(
    screen.getByRole("combobox", { name: "Evaluation metrics" }),
  );
  await user.click(
    screen.getByRole("option", {
      name: "Routing accuracy, answer correctness, and hallucination",
    }),
  );
  expect(
    screen.getByRole("button", { name: "Start the experiment" }),
  ).not.toHaveAttribute("aria-disabled", "true");
});

it("does not select an agent whose name only differs by case", async () => {
  const user = userEvent.setup();
  mockExpected = { data: { skill_names: ["payroll"] } };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));

  expect(
    screen.getByText(
      "The dataset names coworker skills that are not selected: payroll.",
    ),
  ).toBeVisible();
  expect(
    screen.queryByRole("combobox", { name: /^Coworker skills/ }),
  ).toBeNull();
});

it("shows a notice and leaves selection to the user when the names cannot be read", async () => {
  const user = userEvent.setup();
  mockExpected = { isError: true };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));

  expect(
    screen.getByText(/Could not read the coworker skills named in the dataset/),
  ).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Select coworker skills" }),
  ).toBeEnabled();
});

it("starts the run with the auto-selected agents", async () => {
  const user = userEvent.setup();
  mockRunRouting.mockResolvedValue({ eval_id: "eval-1" });
  mockExpected = { data: { skill_names: ["Payroll-clone"] } };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));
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

  expect(mockRunRouting).toHaveBeenCalledWith(
    expect.objectContaining({
      dataset_id: "dataset-1",
      skill_ids: ["payroll-clone"],
      all_active: false,
    }),
  );
});

it("lets the user open the drawer and see the auto-selected agents, with their category", async () => {
  const user = userEvent.setup();
  mockExpected = { data: { skill_names: ["Payroll-clone"] } };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));
  await user.click(
    screen.getByRole("button", { name: "Edit coworker skills" }),
  );

  const drawer = await screen.findByRole("dialog");
  expect(
    within(drawer).getByText("Selected coworker skills (1)"),
  ).toBeVisible();
  expect(within(drawer).getByText("Payroll-clone · HR")).toBeVisible();
});

it("starts over with the new dataset's agents when the dataset changes", async () => {
  const user = userEvent.setup();
  mockExpected = { data: { skill_names: ["Payroll"] } };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));
  expect(agentsField()).toHaveTextContent("Payroll · HR");

  mockExpected = { data: { skill_names: ["Benefits"] } };
  await user.click(screen.getByRole("button", { name: "Choose second" }));

  expect(agentsField()).toHaveTextContent("Benefits · People");
  expect(agentsField()).not.toHaveTextContent("Payroll");
});

it(
  "keeps the user's own choice: they can add another agent and remove the suggested one",
  async () => {
    const user = userEvent.setup();
    mockRunRouting.mockResolvedValue({ eval_id: "eval-1" });
    mockExpected = { data: { skill_names: ["Payroll-clone"] } };
    renderForm();
    await user.click(screen.getByRole("button", { name: "Choose first" }));
    await user.click(
      screen.getByRole("button", { name: "Edit coworker skills" }),
    );
    const drawer = await screen.findByRole("dialog");
    await user.click(
      await within(drawer).findByRole("checkbox", { name: "Benefits" }),
    );
    const selectedList = within(drawer).getByRole("region", {
      name: "Selected coworker skills (2)",
    });
    // Each tag has its own "Remove tag" button; the suggested agent is the first tag.
    await user.click(
      within(selectedList).getAllByRole("button", { name: "Remove tag" })[0],
    );
    await user.click(
      within(drawer).getByRole("button", {
        name: "Use selected coworker skills",
      }),
    );

    // Their choice replaces the suggestion, and the banner says what the dataset still expects.
    expect(agentsField()).toHaveTextContent("Benefits · People");
    expect(agentsField()).not.toHaveTextContent("Payroll-clone");
    expect(
      screen.getByText(
        "The dataset names coworker skills that are not selected: Payroll-clone.",
      ),
    ).toBeVisible();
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
    expect(mockRunRouting).toHaveBeenCalledWith(
      expect.objectContaining({ skill_ids: ["benefits"] }),
    );
  },
  DRAWER_TEST_TIMEOUT,
);

it("tells the user a selected clone's live counterpart is left out, without blocking it", async () => {
  const user = userEvent.setup();
  mockExpected = { data: { skill_names: ["Payroll-clone"] } };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));
  await user.click(
    screen.getByRole("button", { name: "Edit coworker skills" }),
  );
  const drawer = await screen.findByRole("dialog");

  expect(
    within(drawer).getByText(
      "Left out of routing, because their clone is selected: Payroll.",
    ),
  ).toBeVisible();
  // Information only: the counterpart can still be ticked.
  expect(
    await within(drawer).findByRole("checkbox", { name: "Payroll" }),
  ).toBeEnabled();
});

it.each(["failed", "staging"])(
  "does not name a %s parent as left out of routing, since it is not live (BTGAI-4173)",
  async (status) => {
    mockSkills = [{ ...payroll, status }, payrollClone, benefits];
    const user = userEvent.setup();
    mockExpected = { data: { skill_names: ["Payroll-clone"] } };
    renderForm();
    await user.click(screen.getByRole("button", { name: "Choose first" }));
    await user.click(
      screen.getByRole("button", { name: "Edit coworker skills" }),
    );
    const drawer = await screen.findByRole("dialog");

    await within(drawer).findByRole("checkbox", { name: "Payroll-clone" });
    expect(
      within(drawer).queryByText(/Left out of routing/),
    ).not.toBeInTheDocument();
  },
);

it(
  "starts over with the new dataset's agents even after the user edited the first selection",
  async () => {
    const user = userEvent.setup();
    mockExpected = { data: { skill_names: ["Payroll"] } };
    renderForm();
    await user.click(screen.getByRole("button", { name: "Choose first" }));
    await user.click(
      screen.getByRole("button", { name: "Edit coworker skills" }),
    );
    const drawer = await screen.findByRole("dialog");
    await user.click(
      await within(drawer).findByRole("checkbox", { name: "Benefits" }),
    );
    await user.click(
      within(drawer).getByRole("button", {
        name: "Use selected coworker skills",
      }),
    );
    expect(agentsField()).toHaveTextContent("Benefits · People");

    mockExpected = { data: { skill_names: ["Payroll-clone"] } };
    await user.click(screen.getByRole("button", { name: "Choose second" }));

    expect(agentsField()).toHaveTextContent("Payroll-clone · HR");
    expect(agentsField()).not.toHaveTextContent("Benefits");
  },
  DRAWER_TEST_TIMEOUT,
);

it("groups the dataset and the coworker skills under one heading, as designed", async () => {
  const user = userEvent.setup();
  mockExpected = { data: { skill_names: ["Payroll"] } };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));

  expect(screen.getByText("Select dataset and coworker skills")).toBeVisible();
  expect(
    screen.getByText(
      "Select dataset and the coworker skills specified in the dataset will be selected by default.",
    ),
  ).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Edit coworker skills" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Update coworker skills" }),
  ).toBeNull();
});

it(
  "forgets an earlier edit when the user comes back to a dataset after another one (A, B, A)",
  async () => {
    const user = userEvent.setup();
    mockExpected = { data: { skill_names: ["Payroll"] } };
    renderForm();
    await user.click(screen.getByRole("button", { name: "Choose first" }));
    await user.click(
      screen.getByRole("button", { name: "Edit coworker skills" }),
    );
    const drawer = await screen.findByRole("dialog");
    await user.click(
      await within(drawer).findByRole("checkbox", { name: "Benefits" }),
    );
    await user.click(
      within(drawer).getByRole("button", {
        name: "Use selected coworker skills",
      }),
    );
    expect(agentsField()).toHaveTextContent("Benefits · People");

    await user.click(screen.getByRole("button", { name: "Choose second" }));
    await user.click(screen.getByRole("button", { name: "Choose first" }));

    // Dataset A starts over from what it names; the earlier edit does not come back.
    expect(agentsField()).toHaveTextContent("Payroll · HR");
    expect(agentsField()).not.toHaveTextContent("Benefits");
  },
  DRAWER_TEST_TIMEOUT,
);

it("shows a loading skeleton, not an empty agents block, while the names are being looked up", async () => {
  const user = userEvent.setup();
  mockExpected = { data: undefined, isLoading: true, isFetching: true };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));

  expect(
    screen.getByRole("status", {
      name: "Looking up the coworker skills named in the dataset",
    }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Select coworker skills" }),
  ).toBeNull();
  expect(screen.queryByText("Coworker skills")).toBeNull();
});

it("keeps the Start button usable while the lookup is skeletonised only once agents are known", async () => {
  const user = userEvent.setup();
  mockExpected = { data: undefined, isLoading: true, isFetching: true };
  renderForm();
  await user.click(screen.getByRole("button", { name: "Choose first" }));

  // Nothing is selected yet, so Start stays disabled; it does not enable on an empty guess.
  expect(
    screen.getByRole("button", { name: "Start the experiment" }),
  ).toHaveAttribute("aria-disabled", "true");
});

describe("counterpart note with 'All active'", () => {
  // Under 'All active' the server adds the ticked rows to the active agents (BTGAI-4228), so the
  // dataset's draft clone stays in the pool and its live parent is still left out.
  it(
    "still names the live parent when the dataset's clone is a draft",
    async () => {
      const user = userEvent.setup();
      mockExpected = { data: { skill_names: ["Payroll-clone"] } };
      renderForm();
      await user.click(screen.getByRole("button", { name: "Choose first" }));
      await user.click(
        screen.getByRole("button", { name: "Edit coworker skills" }),
      );
      const drawer = await screen.findByRole("dialog");
      expect(within(drawer).getByText(/Left out of routing/)).toBeVisible();

      await user.click(
        within(drawer).getByRole("checkbox", {
          name: /Test against all active coworker skills/,
        }),
      );

      expect(
        within(drawer).getByRole("checkbox", { name: "Payroll-clone" }),
      ).toBeChecked();
      expect(within(drawer).getByText(/Left out of routing/)).toBeVisible();
    },
    DRAWER_TEST_TIMEOUT,
  );

  it(
    "names the parent when the clone is active too",
    async () => {
      const user = userEvent.setup();
      mockSkills = [payroll, { ...payrollClone, status: "active" }, benefits];
      mockExpected = { data: { skill_names: ["Payroll-clone"] } };
      renderForm();
      await user.click(screen.getByRole("button", { name: "Choose first" }));
      await user.click(
        screen.getByRole("button", { name: "Edit coworker skills" }),
      );
      const drawer = await screen.findByRole("dialog");
      await user.click(
        within(drawer).getByRole("checkbox", {
          name: /Test against all active coworker skills/,
        }),
      );

      expect(
        within(drawer).getByText(
          "Left out of routing, because their clone is selected: Payroll.",
        ),
      ).toBeVisible();
    },
    DRAWER_TEST_TIMEOUT,
  );
});
