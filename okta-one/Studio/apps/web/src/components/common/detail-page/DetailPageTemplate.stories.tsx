import type { Meta, StoryObj } from "@storybook/nextjs";
import { Button, Paragraph } from "@okta/odyssey-react-mui";
import { translate as t } from "@/locales/translator";
import { DetailPageTemplate } from "./DetailPageTemplate";
import { useState } from "react";
import { expect, userEvent, within } from "storybook/test";
import { DismissibleCallout } from "../feedback";
import { storyText } from "../../../../.storybook/labels";

const meta = {
  title: "Common/DetailPageTemplate",
  component: DetailPageTemplate,
  args: {
    title: t("studio.storybook.detailPage.title"),
    description: t("studio.storybook.detailPage.description"),
    backLink: { href: "#", label: t("studio.storybook.detailPage.back") },
    children: <Paragraph>{t("studio.storybook.detailPage.content")}</Paragraph>,
  },
} satisfies Meta<typeof DetailPageTemplate>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Default: Story = {};
export const WithFooter: Story = {
  args: {
    footer: (
      <Button
        label={t("studio.storybook.detailPage.save")}
        variant="primary"
        isDisabled
      />
    ),
  },
};
export const Loading: Story = {
  args: { isLoading: true, loadingLabel: storyText("loading") },
  parameters: { a11y: { test: "error" } },
};
function TabsExample() {
  const [tab, setTab] = useState("experiments");
  return (
    <DetailPageTemplate
      title={storyText("title")}
      activeTabId={tab}
      onTabChange={setTab}
      tabsLabel={t("studio.evalNew.datasetDetail.tabs")}
      tabs={[
        {
          id: "experiments",
          label: t("studio.evalNew.datasetDetail.experiments"),
          notificationCount: 8,
          content: <Paragraph>{storyText("message")}</Paragraph>,
        },
        {
          id: "questions",
          label: t("studio.evalNew.datasetDetail.questions"),
          notificationCount: 100,
          content: <Paragraph>{storyText("description")}</Paragraph>,
        },
      ]}
    />
  );
}
export const WithTabs: Story = {
  render: () => <TabsExample />,
  parameters: { a11y: { test: "error" } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole("tab", { name: /Questions/ }));
    await expect(canvas.getByRole("tabpanel")).toHaveTextContent(
      storyText("description"),
    );
  },
};
export const ErrorFeedback: Story = {
  args: {
    notice: (
      <DismissibleCallout
        severity="error"
        role="alert"
        text={storyText("error")}
      />
    ),
  },
  parameters: { a11y: { test: "error" } },
};
export const ConstrainedHeight: Story = {
  ...WithTabs,
  decorators: [
    (Story) => (
      <div style={{ height: 480, overflow: "auto" }}>
        <Story />
      </div>
    ),
  ],
};
