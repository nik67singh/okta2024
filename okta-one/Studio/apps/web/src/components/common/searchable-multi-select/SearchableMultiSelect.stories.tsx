import { useState } from "react";
import { Box } from "@okta/odyssey-react-mui";
import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, fn, userEvent, within } from "storybook/test";
import { translate } from "@/locales/translator";
import {
  SearchableMultiSelect,
  type SearchableMultiSelectProps,
} from "./SearchableMultiSelect";

// Option rows are fixture data standing in for a connector's ui_config.
const options = [
  { label: "Knowledge Articles", value: "Knowledge__kav" },
  {
    description: "Customer support tickets and their comments.",
    label: "Support Cases",
    value: "Case",
  },
  { label: "Solutions", value: "Solution" },
];

function ControlledSelect(args: SearchableMultiSelectProps) {
  const [value, setValue] = useState<string[]>([...args.value]);
  return (
    <SearchableMultiSelect
      {...args}
      onChange={(next) => {
        setValue(next);
        args.onChange(next);
      }}
      value={value}
    />
  );
}

const meta = {
  title: "Studio/Common/Searchable multi-select",
  component: SearchableMultiSelect,
  decorators: [
    (Story) => (
      <Box sx={{ maxWidth: 480, p: 4 }}>
        <Story />
      </Box>
    ),
  ],
  parameters: {
    a11y: { test: "error" },
  },
  args: {
    hint: translate("studio.storybook.searchableMultiSelect.hint"),
    label: translate("studio.storybook.searchableMultiSelect.label"),
    onChange: fn(),
    options,
    value: [],
  },
  render: (args) => <ControlledSelect {...args} />,
} satisfies Meta<typeof SearchableMultiSelect>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Empty: Story = {};

export const WithSelection: Story = {
  args: { value: ["Case"] },
};

export const CustomValuesAllowed: Story = {
  args: { isCustomValueAllowed: true, value: ["Case", "Custom_Object__c"] },
};

export const Optional: Story = {
  args: { isOptional: true },
};

export const WithError: Story = {
  args: {
    errorMessage: translate("studio.storybook.searchableMultiSelect.error"),
  },
};

export const SearchesAndSelects: Story = {
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    const input = canvas.getByRole("combobox", {
      name: translate("studio.storybook.searchableMultiSelect.label"),
    });
    await userEvent.type(input, "supp");
    const body = within(canvasElement.ownerDocument.body);
    await userEvent.click(
      await body.findByRole("option", { name: /Support Cases/ }),
    );
    await expect(args.onChange).toHaveBeenLastCalledWith(["Case"]);
  },
};

export const AddsCustomValue: Story = {
  args: { isCustomValueAllowed: true },
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    const input = canvas.getByRole("combobox", {
      name: translate("studio.storybook.searchableMultiSelect.label"),
    });
    await userEvent.type(input, "Custom_Object__c{Enter}");
    await expect(args.onChange).toHaveBeenLastCalledWith(["Custom_Object__c"]);
  },
};
