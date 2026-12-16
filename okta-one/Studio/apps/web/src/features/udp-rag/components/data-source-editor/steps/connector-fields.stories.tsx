import type { Meta, StoryObj } from "@storybook/nextjs";
import { Box } from "@okta/odyssey-react-mui";
import type { DynamicFormField } from "@/types/dynamic-forms";
import { ConnectorFields } from "./connector-fields";

const fields: DynamicFormField[] = [
  {
    key: "instanceUrl",
    label: "Instance URL",
    type: "display",
    required: false,
    readOnly: true,
  } as DynamicFormField,
  {
    key: "folderIds",
    label: "Folder IDs",
    type: "bulk-list",
    required: true,
    csvDelimiter: "\n",
    placeholder: "Paste or upload folder IDs",
  } as DynamicFormField,
];

const meta = {
  title: "Studio/RAG/Connector fields",
  component: ConnectorFields,
  parameters: {
    a11y: { test: "error" },
  },
  decorators: [
    (Story) => (
      <Box sx={{ maxWidth: 480, p: 4 }}>
        <Story />
      </Box>
    ),
  ],
  args: {
    fields,
    formData: {},
    onChange: () => undefined,
  },
} satisfies Meta<typeof ConnectorFields>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

export const WithError: Story = {
  args: {
    errors: { folderIds: "At least one folder ID is required" },
  },
};
