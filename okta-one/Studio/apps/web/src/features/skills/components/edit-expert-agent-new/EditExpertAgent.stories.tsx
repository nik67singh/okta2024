import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within, waitFor, fn } from "storybook/test";
import { http, HttpResponse } from "msw";
import { getRouter } from "@storybook/nextjs/navigation.mock";
import { EditExpertAgentNew } from ".";
import { NavigationGuardProvider } from "next-navigation-guard";
import { expertAgent } from "../../../../../tests/fixtures/studio-features";
const saved = fn();
const saveHandler = http.put("/api/studio/skills/:id", async ({ request }) => {
  const payload = await request.json();
  saved(payload);
  return HttpResponse.json({ ...expertAgent, ...(payload as object) });
});
const meta = {
  title: "Studio/Coworker Skills/Edit",
  component: EditExpertAgentNew,
  decorators: [
    (Story) => (
      <NavigationGuardProvider>
        <Story />
      </NavigationGuardProvider>
    ),
  ],
  args: { skill: expertAgent },
  parameters: {
    a11y: { test: "error" },
    nextjs: {
      navigation: { pathname: `/coworker-skills/${expertAgent.skill_id}/edit` },
    },
  },
} satisfies Meta<typeof EditExpertAgentNew>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Profile: Story = {};
export const Utterances: Story = {
  parameters: { nextjs: { navigation: { query: { step: "set-utterances" } } } },
};
export const Collisions: Story = {
  ...Utterances,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("button", { name: /Check collisions/i }),
    );
    await expect(await canvas.findByText(/High/)).toBeVisible();
  },
};
export const McpTools: Story = {
  parameters: { nextjs: { navigation: { query: { step: "mcp-tools" } } } },
};
export const Collections: Story = {
  parameters: {
    nextjs: { navigation: { query: { step: "data-collections" } } },
  },
};
export const Ownership: Story = {
  parameters: { nextjs: { navigation: { query: { step: "add-user" } } } },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const trigger = await page.findByRole("button", { name: "Add" });
    await userEvent.click(trigger);
    const dialog = await page.findByRole("dialog");
    await userEvent.type(within(dialog).getByRole("combobox"), "Synthetic");
    await userEvent.click(
      await page.findByRole("option", { name: /Synthetic Owner/ }),
    );
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Add owners" }),
    );
    await waitFor(() =>
      expect(page.queryByRole("dialog")).not.toBeInTheDocument(),
    );
    await expect(
      await page.findByRole("cell", { name: "storybook.synthetic@okta.com" }),
    ).toBeVisible();
    await waitFor(() => expect(trigger).toHaveFocus());
  },
};
export const Review: Story = {
  parameters: { nextjs: { navigation: { query: { step: "review" } } } },
};
export const SubmitReview: Story = {
  beforeEach: () => {
    saved.mockClear();
  },
  parameters: {
    ...Review.parameters,
    msw: { handlers: { agentMutations: [saveHandler] } },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await canvas.findByText("Help employees with support requests.");
    const submit = canvas.getByRole("button", {
      name: "Submit for staging",
    });
    await waitFor(() => expect(submit).toBeEnabled());
    await userEvent.click(submit);
    await waitFor(() => expect(saved).toHaveBeenCalledTimes(1));
    await waitFor(() =>
      expect(getRouter().push).toHaveBeenCalledWith(
        expect.stringContaining("/coworker-skills?"),
      ),
    );
  },
};
export const SaveRecovery: Story = {
  beforeEach: () => {
    saved.mockClear();
  },
  parameters: {
    msw: {
      handlers: {
        agentMutations: [
          http.put(
            "/api/studio/skills/:id",
            () =>
              HttpResponse.json(
                { detail: "Synthetic edit failure" },
                { status: 500 },
              ),
            { once: true },
          ),
          saveHandler,
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const instruction = await page.findByRole("textbox", {
      name: "System instruction",
    });
    await waitFor(() =>
      expect(instruction).toHaveValue("Help employees with support requests."),
    );
    const save = page.getByRole("button", { name: "Save as draft" });
    await waitFor(() => expect(save).toBeEnabled());
    await userEvent.click(save);
    await expect(await page.findByText(/Synthetic edit failure/)).toBeVisible();
    await userEvent.click(save);
    await waitFor(() =>
      expect(saved).toHaveBeenCalledWith(
        expect.objectContaining({
          skill_name: expertAgent.skill_name,
          utterances: [],
        }),
      ),
    );
  },
};
