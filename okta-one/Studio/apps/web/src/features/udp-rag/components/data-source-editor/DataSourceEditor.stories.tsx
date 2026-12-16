import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { DataSourceEditor } from ".";

const meta = {
  title: "Studio/RAG/Data Source Editor",
  component: DataSourceEditor,
  parameters: {
    a11y: { test: "error" },
    nextjs: { navigation: { pathname: "/udp-rag/sources/new" } },
  },
  args: { mode: "add" },
} satisfies Meta<typeof DataSourceEditor>;

export default meta;
type Story = StoryObj<typeof meta>;

export const DefineData: Story = {};

export const RequiredNameValidation: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("button", { name: /^Next$/i }),
    );
    await expect(
      await canvas.findByText("Enter a data source name."),
    ).toBeInTheDocument();
  },
};

export const EditDraft: Story = {
  args: {
    mode: "edit",
    documentId: "source-draft-1",
    initialData: {
      name: "HR Policy Documents",
      description: "Policies for employees",
      sourceType: "confluence",
      dbDataSourceType: "confluence",
      sourceConfig: {},
      sourceName: "HR Policy Documents",
      customTags: ["hr"],
      exclusionFilters: [],
      classification: "INTERNAL",
      piiPolicy: "redact",
      ownerEmails: ["storybook.synthetic@okta.com"],
      status: "draft",
    },
  },
};
