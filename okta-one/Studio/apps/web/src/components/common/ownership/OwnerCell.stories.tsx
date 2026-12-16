import { Box } from "@okta/odyssey-react-mui";
import type { Meta, StoryObj } from "@storybook/nextjs";
import { OwnerCell } from "./OwnerCell";

const meta = {
  title: "Studio/Common/Owner cell",
  component: OwnerCell,
  decorators: [
    (Story) => (
      <Box sx={{ p: 4 }}>
        <Story />
      </Box>
    ),
  ],
  parameters: {
    a11y: { test: "error" },
  },
  args: {
    ownerName: "Alexandra Smith",
    ownerNames: ["Alexandra Smith"],
  },
} satisfies Meta<typeof OwnerCell>;

export default meta;
type Story = StoryObj<typeof meta>;

export const SingleOwner: Story = {};

export const MultipleOwners: Story = {
  args: {
    ownerNames: ["Alexandra Smith", "Jane Doe", "Sam Lee"],
  },
};
