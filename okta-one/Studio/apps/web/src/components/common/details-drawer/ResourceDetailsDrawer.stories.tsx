import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { Button, Paragraph } from "@okta/odyssey-react-mui";
import { ResourceDetailsDrawer } from "./ResourceDetailsDrawer";
import { DismissibleCallout } from "../feedback";
import { storyText as t } from "../../../../.storybook/labels";
type State = "ready" | "loading" | "empty" | "error";
function Example({
  state = "ready",
  subtitle = false,
  long = false,
}: {
  state?: State;
  subtitle?: boolean;
  long?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(state === "error");
  return (
    <>
      <Button
        label={t("open")}
        variant="primary"
        onClick={() => setOpen(true)}
      />
      <ResourceDetailsDrawer
        isOpen={open}
        onClose={() => setOpen(false)}
        title={t("title")}
        subtitle={subtitle ? t("description") : undefined}
        size="lg"
        source={{
          type: "data",
          data:
            state === "empty" || state === "loading"
              ? undefined
              : { description: t("description") },
          isLoading: state === "loading",
          isError: failed,
          refetch: () => setFailed(false),
        }}
        errorState={({ refetch }) => (
          <DismissibleCallout
            severity="error"
            text={t("error")}
            linkText={t("retry")}
            onLinkClick={() => void refetch?.()}
          />
        )}
        primaryAction={{
          label: t("save"),
          onClick: () => setOpen(false),
          isDisabled: state !== "ready",
        }}
        renderDetails={(data) => (
          <>
            {Array.from({ length: long ? 30 : 1 }, (_, index) => (
              <Paragraph key={index}>{data.description}</Paragraph>
            ))}
          </>
        )}
      />
    </>
  );
}
const meta = {
  title: "Common/ResourceDetailsDrawer",
  component: Example,
  parameters: { a11y: { test: "error" } },
  play: async ({ canvasElement }) => {
    await userEvent.click(
      within(canvasElement).getByRole("button", { name: t("open") }),
    );
  },
} satisfies Meta<typeof Example>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Populated: Story = {};
export const Loading: Story = { args: { state: "loading" } };
export const Empty: Story = { args: { state: "empty" } };
export const ErrorWithRetry: Story = {
  args: { state: "error" },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(page.getByRole("button", { name: t("open") }));
    await userEvent.click(await page.findByText(t("retry")));
    await expect(page.getByText(t("description"))).toBeVisible();
  },
};
export const SubtitleAndLongContent: Story = {
  args: { subtitle: true, long: true },
};
export const FooterAction: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const trigger = within(canvasElement).getByRole("button", {
      name: t("open"),
    });
    await userEvent.click(trigger);
    await userEvent.click(await page.findByRole("button", { name: t("save") }));
    await expect(trigger).toHaveFocus();
  },
};
export const KeyboardDismissal: Story = {
  args: { subtitle: true },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const trigger = page.getByRole("button", { name: t("open") });
    await userEvent.click(trigger);
    await expect(await page.findByRole("dialog")).toBeVisible();
    await userEvent.keyboard("{Escape}");
    await expect(trigger).toHaveFocus();
  },
};
