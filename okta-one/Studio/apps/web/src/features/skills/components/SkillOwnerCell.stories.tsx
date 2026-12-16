import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { Box } from "@okta/odyssey-react-mui";
import { SkillOwnerCell } from "./SkillOwnerCell";

const owner = (displayName: string, email: string) => ({
  display_name: displayName,
  email,
  status: "active",
  user_id: email,
});

const meta = {
  title: "Studio/Expert Agents/SkillOwnerCell",
  component: SkillOwnerCell,
  parameters: { a11y: { test: "error" } },
  decorators: [
    (Story) => (
      <Box sx={{ p: 4, maxInlineSize: 240 }}>
        <Story />
      </Box>
    ),
  ],
} satisfies Meta<typeof SkillOwnerCell>;
export default meta;
type Story = StoryObj<typeof meta>;

export const SingleOwner: Story = {
  args: {
    skill: { owners: [owner("Finance Owner", "finance.owner@example.test")] },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("Finance Owner")).toBeInTheDocument();
    await expect(canvas.queryByText(/^\+\d+$/)).not.toBeInTheDocument();
  },
};

export const MultipleOwners: Story = {
  args: {
    skill: {
      owners: [
        owner("Finance Owner", "finance.owner@example.test"),
        owner("Backup Owner", "backup.owner@example.test"),
        owner("Audit Owner", "audit.owner@example.test"),
      ],
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("+2")).toBeInTheDocument();
    await userEvent.tab();
    await expect(
      await within(document.body).findByRole("tooltip"),
    ).toHaveTextContent("Finance Owner, Backup Owner, Audit Owner");
  },
};

export const CreatorFallback: Story = {
  args: { skill: { owners: [], created_by: "jane.doe@example.test" } },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("Jane Doe"),
    ).toBeInTheDocument();
  },
};
