import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentType, ReactNode } from "react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { AgentPicker, type AgentSelection } from "./AgentPicker";

type Agent = { skill_id: string; skill_name: string; status: string };
const agents: Agent[] = [
  { skill_id: "a", skill_name: "Alpha", status: "active" },
  { skill_id: "b", skill_name: "Bravo", status: "active" },
  { skill_id: "c", skill_name: "Charlie", status: "staging" },
  { skill_id: "d", skill_name: "Delta", status: "draft" },
];

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    skills: {
      useList: () => ({
        data: agents,
        isPending: false,
        isError: false,
        isFetching: false,
      }),
    },
  },
}));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: () => ({ owns: () => false }),
}));
jest.mock("@okta/odyssey-react-mui/labs", () => ({
  DataFilters: () => null,
}));
jest.mock("@/components/common/details-drawer/SubtitleDrawer", () => ({
  SubtitleDrawer: ({
    children,
    primaryCallToActionComponent,
  }: {
    children: ReactNode;
    primaryCallToActionComponent: ReactNode;
  }) => (
    <div>
      {children}
      {primaryCallToActionComponent}
    </div>
  ),
}));
// Renders the selection column for every agent so rows can be toggled directly.
jest.mock("@/components/common/listing/organisms/ListingDataViewTable", () => ({
  ListingDataViewTable: ({
    tableLayoutOptions,
  }: {
    tableLayoutOptions: {
      columns: {
        Header?: ComponentType;
        Cell?: ComponentType<{ row: { original: Agent } }>;
      }[];
    };
  }) => {
    const { Header, Cell } = tableLayoutOptions.columns[0];
    return (
      <div data-testid="table">
        {Header && <Header />}
        {Cell &&
          agents.map((agent) => (
            <Cell
              key={agent.skill_id}
              row={{ original: agent }}
            />
          ))}
      </div>
    );
  },
}));

const allActiveLabel = "Test against all active coworker skills in Okta One";
const confirmLabel = "Use selected coworker skills";

function setup(selection: AgentSelection = { agents: [], allActive: false }) {
  const onConfirm = jest.fn();
  render(
    <OdysseyProvider>
      <AgentPicker
        selection={selection}
        onConfirm={onConfirm}
        onClose={jest.fn()}
      />
    </OdysseyProvider>,
  );
  const table = within(screen.getByTestId("table"));
  const confirm = () =>
    userEvent.click(screen.getByRole("button", { name: confirmLabel }));
  const confirmed = () => {
    const selection = onConfirm.mock.lastCall![0] as AgentSelection;
    return {
      allActive: selection.allActive,
      ids: selection.agents.map((agent) => agent.skill_id).sort(),
    };
  };
  return { table, confirm, confirmed };
}

it("keeps all-active when nothing is deselected and selects only active agents", async () => {
  const { table, confirm, confirmed } = setup();
  await userEvent.click(screen.getByRole("checkbox", { name: allActiveLabel }));

  // The server resolves all_active to status == "active", so approved/draft agents stay unselected.
  expect(table.getByRole("checkbox", { name: "Alpha" })).toBeChecked();
  expect(table.getByRole("checkbox", { name: "Bravo" })).toBeChecked();
  expect(table.getByRole("checkbox", { name: "Charlie" })).not.toBeChecked();
  expect(table.getByRole("checkbox", { name: "Delta" })).not.toBeChecked();

  await confirm();
  expect(confirmed()).toEqual({ allActive: true, ids: ["a", "b"] });
});

it("drops all-active when an agent row is deselected", async () => {
  const { table, confirm, confirmed } = setup();
  await userEvent.click(screen.getByRole("checkbox", { name: allActiveLabel }));
  await userEvent.click(table.getByRole("checkbox", { name: "Bravo" }));

  expect(
    screen.getByRole("checkbox", { name: allActiveLabel }),
  ).not.toBeChecked();
  await confirm();
  expect(confirmed()).toEqual({ allActive: false, ids: ["a"] });
});

it("drops all-active when a selected agent tag is removed", async () => {
  const { confirm, confirmed } = setup();
  await userEvent.click(screen.getByRole("checkbox", { name: allActiveLabel }));
  const tags = within(
    screen.getByRole("region", { name: "Selected coworker skills (2)" }),
  );
  // A tag reads "<name> · <category>".
  const alphaTag = tags.getByText(/^Alpha\b/).closest(".MuiChip-root")!;
  await userEvent.click(alphaTag.querySelector(".MuiChip-deleteIcon")!);

  await confirm();
  expect(confirmed()).toEqual({ allActive: false, ids: ["b"] });
});

it("drops all-active when the header checkbox changes the selection", async () => {
  const { table, confirm, confirmed } = setup();
  await userEvent.click(screen.getByRole("checkbox", { name: allActiveLabel }));
  await userEvent.click(
    table.getByRole("checkbox", { name: "Select coworker skills" }),
  );

  await confirm();
  expect(confirmed()).toEqual({ allActive: false, ids: ["a", "b", "c", "d"] });
});

it("restores all-active when it is re-ticked after a deselection", async () => {
  const { table, confirm, confirmed } = setup();
  const allActive = () =>
    screen.getByRole("checkbox", { name: allActiveLabel });
  await userEvent.click(allActive());
  await userEvent.click(table.getByRole("checkbox", { name: "Alpha" }));
  await userEvent.click(allActive());

  expect(table.getByRole("checkbox", { name: "Alpha" })).toBeChecked();
  await confirm();
  expect(confirmed()).toEqual({ allActive: true, ids: ["a", "b"] });
});

it("keeps earlier non-active picks when all-active is ticked", async () => {
  const { table, confirm, confirmed } = setup();
  await userEvent.click(table.getByRole("checkbox", { name: "Charlie" }));
  await userEvent.click(screen.getByRole("checkbox", { name: allActiveLabel }));

  // The server adds the picked agents to the active ones, so Charlie still runs (BTGAI-4228).
  expect(table.getByRole("checkbox", { name: "Charlie" })).toBeChecked();
  await confirm();
  expect(confirmed()).toEqual({ allActive: true, ids: ["a", "b", "c"] });
});

it("keeps the dataset's own draft agent when all-active is ticked", async () => {
  const { table, confirm, confirmed } = setup({
    agents: [{ skill_id: "d", skill_name: "Delta" }],
    allActive: false,
  });
  await userEvent.click(screen.getByRole("checkbox", { name: allActiveLabel }));

  expect(table.getByRole("checkbox", { name: "Delta" })).toBeChecked();
  await confirm();
  expect(confirmed()).toEqual({ allActive: true, ids: ["a", "b", "d"] });
});
