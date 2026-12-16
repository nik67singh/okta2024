import type { Meta, StoryObj } from "@storybook/nextjs";
import { Box } from "@okta/odyssey-react-mui";
import { SkeletonShimmer, LoadingSkeleton, TableSkeleton } from ".";
import { WorkflowStepperSkeleton } from "../workflow-stepper/organisms/WorkflowStepperSkeleton";
import { storyText as t } from "../../../../.storybook/labels";
const meta = {
  title: "Common/Skeletons",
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
export const Shimmer: Story = {
  render: () => (
    <SkeletonShimmer
      width="70%"
      height={24}
    />
  ),
};
export const Loading: Story = {
  render: () => (
    <LoadingSkeleton
      label={t("loading")}
      rows={4}
    />
  ),
};
export const Table: Story = {
  render: () => (
    <TableSkeleton
      label={t("loading")}
      rows={5}
      columns={4}
    />
  ),
};
export const Composed: Story = {
  render: () => (
    <LoadingSkeleton label={t("loading")}>
      <SkeletonShimmer
        width="40%"
        height={32}
      />
      <SkeletonShimmer
        width="85%"
        height={20}
      />
      <SkeletonShimmer
        width="100%"
        height={120}
      />
    </LoadingSkeleton>
  ),
};
export const Workflow: Story = {
  render: () => (
    <WorkflowStepperSkeleton
      label={t("loading")}
      backLink={{ href: "#", label: t("title") }}
    />
  ),
};
