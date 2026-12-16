import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, within } from "storybook/test";
import { PageErrorCallout } from ".";
import { storyText as t } from "../../../../.storybook/labels";

const meta = {
  title: "Common/Feedback/Page Error Callout",
  component: PageErrorCallout,
  parameters: { a11y: { test: "error" } },
  args: {
    text: t("error"),
    title: t("title"),
  },
} satisfies Meta<typeof PageErrorCallout>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("alert");
    await expect(alert).toHaveTextContent(t("title"));
    await expect(alert).toHaveTextContent(t("error"));
  },
};

export const WithoutTitle: Story = {
  args: { title: undefined },
};
