import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within, waitFor } from "storybook/test";
import { Box } from "@okta/odyssey-react-mui";
import { http, HttpResponse } from "msw";
import { DatasetRunNotices } from "./DatasetActiveRun";
import { dataset } from "../../../../.storybook/fixtures";
import { translate } from "@/locales/translator";

const datasets = ["Support", "Finance", "Workplace"].map((name, index) => ({
  ...dataset,
  id: `dataset-${index}`,
  name,
  active_run: { eval_id: `job-${index}` },
}));
const meta = {
  title: "Studio/Evaluation/RunningNotices",
  component: DatasetRunNotices,
  args: { datasets: datasets.slice(0, 1) },
  parameters: { a11y: { test: "error" } },
  decorators: [
    (Story) => (
      <Box sx={{ p: 4 }}>
        <Story />
      </Box>
    ),
  ],
} satisfies Meta<typeof DatasetRunNotices>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Single: Story = {};
export const Multiple: Story = {
  args: { datasets },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("button", {
        name: translate("studio.evalNew.run.showMore", { count: 2 }),
      }),
    );
    await expect(canvas.getByRole("link", { name: "Finance" })).toBeVisible();
    await userEvent.click(
      canvas.getByRole("button", {
        name: translate("studio.evalNew.run.showLess"),
      }),
    );
    await expect(
      canvas.queryByRole("link", { name: "Finance" }),
    ).not.toBeInTheDocument();
  },
};
export const ReadOnly: Story = {
  parameters: {
    msw: {
      handlers: {
        status: [
          http.get("/api/studio/eval/status/:id", ({ params }) =>
            HttpResponse.json({
              eval_id: params.id,
              status: "running",
              total: 100,
              completed: 20,
              permissions: { canCancel: false },
            }),
          ),
        ],
      },
    },
  },
};
export const Cancelling: Story = {
  parameters: {
    msw: {
      handlers: {
        status: [
          http.get("/api/studio/eval/status/:id", ({ params }) =>
            HttpResponse.json({
              eval_id: params.id,
              status: "cancelling",
              total: 100,
              completed: 20,
              permissions: { canCancel: true },
            }),
          ),
        ],
      },
    },
  },
};
export const Cancelled: Story = {
  parameters: {
    msw: {
      handlers: {
        status: [
          http.get(
            "/api/studio/eval/status/:id",
            ({ params }) =>
              HttpResponse.json({
                eval_id: params.id,
                status: "running",
                total: 100,
                completed: 20,
                permissions: { canCancel: true },
              }),
            { once: true },
          ),
          http.get("/api/studio/eval/status/:id", ({ params }) =>
            HttpResponse.json({
              eval_id: params.id,
              status: "cancelled",
              total: 100,
              completed: 20,
            }),
          ),
        ],
        cancel: [
          http.post("/api/studio/eval/cancel/:id", () =>
            HttpResponse.json({ status: "cancelled" }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("link", {
        name: translate("studio.evalNew.run.cancel"),
      }),
    );
    const notice = await canvas.findByText(
      translate("studio.evalNew.run.cancelled", { name: "Support" }),
    );
    await waitFor(() => expect(notice).toBeVisible());
  },
};
export const Completed: Story = {
  parameters: {
    msw: {
      handlers: {
        status: [
          http.get(
            "/api/studio/eval/status/:id",
            ({ params }) =>
              HttpResponse.json({
                eval_id: params.id,
                status: "running",
                total: 100,
                completed: 20,
                permissions: { canCancel: false },
              }),
            { once: true },
          ),
          http.get("/api/studio/eval/status/:id", ({ params }) =>
            HttpResponse.json({
              eval_id: params.id,
              status: "completed",
              total: 100,
              completed: 100,
            }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const notice = await page.findByText(
      translate("studio.evalNew.run.completed", { name: "Support" }),
      {},
      { timeout: 10000 },
    );
    await waitFor(() => expect(notice).toBeVisible());
  },
};
