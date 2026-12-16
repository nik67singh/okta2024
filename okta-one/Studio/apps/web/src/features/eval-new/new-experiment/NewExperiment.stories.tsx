import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { delay, http, HttpResponse } from "msw";
import { NewExperiment } from "./NewExperiment";
import { agents, dataset } from "../../../../.storybook/fixtures";

// BTGAI-3472: the agents a dataset names are selected for the user, their category is shown, a
// banner lists expected agents that are not selected, and a selected clone's live counterpart is
// called out in the drawer.
const live = {
  ...agents[0],
  skill_name: "Payroll",
  category_display_name: "HR",
};
const clone = {
  ...agents[1],
  skill_name: "Payroll-clone",
  status: "draft",
  source_skill_id: live.skill_id,
  source_skill_name: live.skill_name,
  category_display_name: "HR",
};
const benefits = {
  ...agents[2],
  skill_name: "Benefits",
  category_display_name: "People",
};
const catalog = [live, clone, benefits];

// Overrides the shared "agents" group so the form sees this catalog, not the default agents.
const expectedHandlers = (names: string[], skills: unknown[] = catalog) => ({
  agents: [http.get("/api/studio/skills", () => HttpResponse.json(skills))],
  expectedSkills: [
    http.get("/api/studio/eval/datasets/:id/expected-skills", () =>
      HttpResponse.json({ skill_names: names }),
    ),
  ],
});

const meta = {
  title: "Studio/Evaluation/NewExperiment",
  component: NewExperiment,
  parameters: {
    a11y: { test: "error" },
    // Most states start from a dataset (the dataset list's "New experiment" link carries its id).
    nextjs: { navigation: { query: { datasetId: dataset.id } } },
  },
} satisfies Meta<typeof NewExperiment>;
export default meta;
type Story = StoryObj<typeof meta>;

const agentsField = (page: ReturnType<typeof within>) =>
  page.findByRole("combobox", { name: /^Coworker skills/ });

export const AutoSelectedFromDataset: Story = {
  parameters: {
    msw: { handlers: expectedHandlers(["Payroll-clone", "Benefits"]) },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const field = await agentsField(page);
    await expect(field).toHaveTextContent("Payroll-clone · HR");
    await expect(field).toHaveTextContent("Benefits · People");
    await expect(
      page.getByText(/Coworker skills in the dataset are selected by default/),
    ).toBeVisible();
    await expect(page.queryByText(/not selected:/)).toBeNull();
  },
};

export const MissingFromDataset: Story = {
  parameters: {
    msw: { handlers: expectedHandlers(["Payroll-clone", "Retired agent"]) },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await expect(await agentsField(page)).toHaveTextContent(
      "Payroll-clone · HR",
    );
    await expect(
      page.getByText(
        "The dataset names coworker skills that are not selected: Retired agent.",
      ),
    ).toBeVisible();
  },
};

export const ExpectedSkillsUnavailable: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: [
          http.get("/api/studio/skills", () => HttpResponse.json(catalog)),
        ],
        expectedSkills: [
          http.get("/api/studio/eval/datasets/:id/expected-skills", () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 502 }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await expect(
      await page.findByText(
        /Could not read the coworker skills named in the dataset/,
      ),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Select coworker skills" }),
    ).toBeEnabled();
  },
};

export const CounterpartNoteInDrawer: Story = {
  parameters: { msw: { handlers: expectedHandlers(["Payroll-clone"]) } },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await agentsField(page);
    await userEvent.click(
      page.getByRole("button", { name: "Edit coworker skills" }),
    );
    const drawer = await page.findByRole("dialog");
    await expect(
      within(drawer).getByText(
        "Left out of routing, because their clone is selected: Payroll.",
      ),
    ).toBeVisible();
    // Information only: the live agent can still be ticked.
    await expect(
      await within(drawer).findByRole("checkbox", { name: "Payroll" }),
    ).toBeEnabled();
  },
};

// BTGAI-4173: a parent that is not live (here Failed) was never going to be routed, so the drawer
// does not claim it is left out.
export const NoCounterpartNoteForFailedParent: Story = {
  parameters: {
    msw: {
      handlers: expectedHandlers(
        ["Payroll-clone"],
        [{ ...live, status: "failed" }, clone, benefits],
      ),
    },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await agentsField(page);
    await userEvent.click(
      page.getByRole("button", { name: "Edit coworker skills" }),
    );
    const drawer = await page.findByRole("dialog");
    await within(drawer).findByRole("checkbox", { name: "Payroll-clone" });
    await expect(
      within(drawer).queryByText(/Left out of routing/),
    ).not.toBeInTheDocument();
  },
};

// Before a dataset is chosen: the design shows the section heading and one "Select dataset"
// button, with the coworker skills appearing once a dataset is picked.
export const NoDatasetYet: Story = {
  parameters: { nextjs: { navigation: { query: { datasetId: "" } } } },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await expect(
      await page.findByText("Select dataset and coworker skills"),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Select dataset" }),
    ).toBeVisible();
    // The coworker skills follow from the dataset, so they are not offered yet.
    await expect(page.queryByText("Coworker skills")).toBeNull();
    await expect(
      page.queryByRole("button", { name: "Select coworker skills" }),
    ).toBeNull();
  },
};

// While the dataset's agent names are being looked up the agents block shows a skeleton, so it
// does not read as "nothing found".
export const LookingUpAgents: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: [
          http.get("/api/studio/skills", () => HttpResponse.json(catalog)),
        ],
        expectedSkills: [
          http.get(
            "/api/studio/eval/datasets/:id/expected-skills",
            async () => {
              await delay("infinite");
              return HttpResponse.json({ skill_names: [] });
            },
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await expect(
      await page.findByRole("status", {
        name: "Looking up the coworker skills named in the dataset",
      }),
    ).toBeVisible();
    await expect(
      page.queryByRole("button", { name: "Select coworker skills" }),
    ).toBeNull();
  },
};
