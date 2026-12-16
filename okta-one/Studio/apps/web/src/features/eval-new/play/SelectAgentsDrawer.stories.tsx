import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { Button } from "@okta/odyssey-react-mui";
import { http, HttpResponse, delay } from "msw";
import { SelectAgentsDrawer } from "./SelectAgentsDrawer";
import { agents } from "../../../../.storybook/fixtures";
import { translate as t } from "@/locales/translator";
import { storyText } from "../../../../.storybook/labels";
const label = () => t("studio.evalNew.playSelectAgentsDrawer.title");
function Example() {
  const [open, setOpen] = useState(false);
  const [ids, setIds] = useState(new Set<string>());
  return (
    <>
      <Button
        label={label()}
        variant="primary"
        onClick={() => setOpen(true)}
      />
      <SelectAgentsDrawer
        isOpen={open}
        onClose={() => setOpen(false)}
        selectedSkillIds={ids}
        onApply={setIds}
      />
      <output aria-label={storyText("selected")}>{ids.size}</output>
    </>
  );
}
const meta = {
  title: "Studio/Evaluation/AgentPicker",
  component: Example,
  parameters: { a11y: { test: "error" } },
  play: async ({ canvasElement }) => {
    await userEvent.click(
      within(canvasElement).getByRole("button", { name: label() }),
    );
  },
} satisfies Meta<typeof Example>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Populated: Story = {};
export const Loading: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: [
          http.get("/api/studio/skills", async () => {
            await delay("infinite");
            return HttpResponse.json([]);
          }),
        ],
      },
    },
  },
};
export const Empty: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: [http.get("/api/studio/skills", () => HttpResponse.json([]))],
      },
    },
  },
};
export const Error: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: [
          http.get("/api/studio/skills", () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
          ),
        ],
      },
    },
  },
};
export const SelectionAndFocus: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const trigger = within(canvasElement).getByRole("button", {
      name: label(),
    });
    await userEvent.click(trigger);
    const row = await page.findByRole("row", {
      name: new RegExp(agents[0].skill_name),
    });
    await userEvent.click(within(row).getByRole("checkbox"));
    await userEvent.click(page.getByRole("button", { name: "Next page" }));
    const next = await page.findByRole("row", {
      name: new RegExp(agents[10].skill_name),
    });
    await userEvent.click(within(next).getByRole("checkbox"));
    await userEvent.click(
      page.getByRole("button", {
        name: t("studio.evalNew.playSelectAgentsDrawer.apply"),
      }),
    );
    await expect(
      within(canvasElement).getByLabelText(storyText("selected")),
    ).toHaveTextContent("2");
    await expect(trigger).toHaveFocus();
  },
};
