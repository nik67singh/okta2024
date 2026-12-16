import type { Meta, StoryObj } from "@storybook/nextjs";
import { fn, expect, userEvent, within } from "storybook/test";
import { DatasetExperimentPreviewTable } from "./DatasetExperimentPreview";
import { dataset } from "../../../../.storybook/fixtures";
import { getRouter } from "@storybook/nextjs/navigation.mock";
const meta = {
  title: "Studio/Evaluation/ExperimentPreviews",
  component: DatasetExperimentPreviewTable,
  args: { dataset, onRetry: fn(), isRefreshing: false },
  parameters: { a11y: { test: "error" } },
} satisfies Meta<typeof DatasetExperimentPreviewTable>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Populated: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const link = await canvas.findByRole("link", {
      name: dataset.experiments![0].name!,
    });
    await userEvent.click(link);
    await expect(getRouter().push).toHaveBeenCalledWith(
      `/datasets/${dataset.id}/experiments/session-1`,
    );
    // BTGAI-3910: an in-app link opens in the same tab and carries no external-link icon.
    const agents = canvas.getByRole("link", { name: /1 coworker skill/ });
    await expect(agents).not.toHaveAttribute("target");
    await expect(agents.querySelector("svg")).toBeNull();
    // Both links point at the same URL, so reset the mock first: otherwise the experiment link's
    // earlier push would satisfy this check even if this link navigated natively.
    getRouter().push.mockClear();
    await userEvent.click(agents);
    await expect(getRouter().push).toHaveBeenCalledTimes(1);
    await expect(getRouter().push).toHaveBeenCalledWith(
      `/datasets/${dataset.id}/experiments/session-1`,
    );
  },
};
export const Empty: Story = {
  args: { dataset: { ...dataset, experiments: [], experiment_count: 0 } },
};
export const Unavailable: Story = {
  args: { dataset: { ...dataset, experiments: undefined } },
  play: async ({ canvasElement, args }) => {
    await userEvent.click(await within(canvasElement).findByText(/retry/i));
    await expect(args.onRetry).toHaveBeenCalledOnce();
  },
};
export const MissingMetrics: Story = {
  args: {
    dataset: {
      ...dataset,
      experiments: [{ ...dataset.experiments![0], metrics: null }],
    },
  },
};
export const LongName: Story = {
  args: {
    dataset: {
      ...dataset,
      experiments: [
        {
          ...dataset.experiments![0],
          name: "Employee-support-routing-evaluation-with-a-long-descriptive-name-for-layout-validation",
        },
      ],
    },
  },
};
export const Running: Story = {
  args: {
    dataset: {
      ...dataset,
      active_run: { eval_id: "run-1" },
      experiments: [
        {
          ...dataset.experiments![0],
          status: "running",
          total: 100,
          completed: 20,
        },
      ],
    },
  },
};
