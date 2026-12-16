import { Box } from "@okta/odyssey-react-mui";
import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, fn, userEvent, within } from "storybook/test";
import { ChipListInput } from "./ChipListInput";

const meta = {
  title: "Studio/Common/Chip list input",
  component: ChipListInput,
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
    addLabel: "Add",
    uploadLabel: "Upload CSV",
    items: [],
    label: "Folder IDs",
    onChange: fn(),
    placeholder: "Paste or upload folder IDs",
  },
} satisfies Meta<typeof ChipListInput>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Empty: Story = {};

export const WithItems: Story = {
  args: {
    items: ["folder-1", "folder-2"],
  },
};

export const WithError: Story = {
  args: {
    errorMessage: "At least one folder ID is required",
  },
};

export const UploadDisabled: Story = {
  args: {
    allowCsvUpload: false,
  },
};

export const AddsOneValue: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await userEvent.type(canvas.getByLabelText("Folder IDs"), "folder-3");
    await userEvent.click(canvas.getByRole("button", { name: "Add" }));
    await expect(args.onChange).toHaveBeenCalledWith(["folder-3"]);
  },
};
