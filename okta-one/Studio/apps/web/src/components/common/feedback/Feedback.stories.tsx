import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { Box, Button, Tooltip } from "@okta/odyssey-react-mui";
import { DismissibleCallout, DottedSpinner } from ".";
import { storyText as t } from "../../../../.storybook/labels";

const meta = {
  title: "Common/Feedback",
  parameters: { a11y: { test: "error" } },
  decorators: [
    (Story) => (
      <Box sx={{ p: 4 }}>
        <Story />
      </Box>
    ),
  ],
} satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;
function Notice({
  severity = "info",
  retry = false,
}: {
  severity?: "info" | "success" | "warning" | "error";
  retry?: boolean;
}) {
  const [visible, setVisible] = useState(true);
  const [failed, setFailed] = useState(retry);
  if (!visible) return null;
  return (
    <DismissibleCallout
      severity={failed ? "error" : severity}
      role={failed ? "alert" : "status"}
      text={t(failed ? "error" : "message")}
      closeLabel={t("dismiss")}
      onClose={() => setVisible(false)}
      linkText={failed ? t("retry") : undefined}
      onLinkClick={failed ? () => setFailed(false) : undefined}
    />
  );
}
export const Info: Story = {
  render: () => <Notice />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole("button", { name: t("dismiss") }));
    await expect(canvas.queryByRole("status")).not.toBeInTheDocument();
  },
};
export const Success: Story = { render: () => <Notice severity="success" /> };
export const Warning: Story = { render: () => <Notice severity="warning" /> };
export const Error: Story = { render: () => <Notice severity="error" /> };
export const Retry: Story = {
  render: () => <Notice retry />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByText(t("retry")));
    await expect(canvas.getByRole("status")).toHaveTextContent(t("message"));
  },
};
export const Actions: Story = {
  render: () => (
    <DismissibleCallout
      severity="info"
      text={undefined}
    >
      <p>{t("message")}</p>
      <Button
        label={t("save")}
        variant="floating"
        onClick={() => undefined}
      />
    </DismissibleCallout>
  ),
};
export const SpinnerWithTooltip: Story = {
  render: () => (
    <Tooltip
      text={t("loading")}
      ariaType="description"
    >
      <span
        tabIndex={0}
        role="status"
        aria-label={t("loading")}
      >
        <DottedSpinner />
      </span>
    </Tooltip>
  ),
  play: async ({ canvasElement }) => {
    await userEvent.tab();
    await expect(
      within(canvasElement.ownerDocument.body).getByRole("status"),
    ).toHaveFocus();
  },
};
