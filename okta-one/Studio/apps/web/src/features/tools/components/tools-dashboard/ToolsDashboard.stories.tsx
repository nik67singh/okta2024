import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within, waitFor } from "storybook/test";
import { delay, http, HttpResponse } from "msw";
import { ToolsDashboard } from ".";
import { toolsDashboardTranslations as t } from "./translations";
import { tools } from "../../../../../tests/fixtures/studio-features";

const meta = {
  title: "Studio/Tools/Listing",
  component: ToolsDashboard,
  parameters: { a11y: { test: "error" } },
} satisfies Meta<typeof ToolsDashboard>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Populated: Story = {};
export const Loading: Story = {
  parameters: {
    msw: {
      handlers: {
        tools: [
          http.get("/api/studio/tools", async () => {
            await delay("infinite");
            return HttpResponse.json([]);
          }),
        ],
      },
    },
  },
};
export const Empty: Story = {
  parameters: {
    msw: {
      handlers: {
        tools: [http.get("/api/studio/tools", () => HttpResponse.json([]))],
      },
    },
  },
};
export const ApiError: Story = {
  parameters: {
    msw: {
      handlers: {
        tools: [
          http.get("/api/studio/tools", () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
          ),
        ],
      },
    },
  },
};
export const Search: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await canvas.findByRole("link", { name: tools[0].mcpServerName! });
    await userEvent.type(
      canvas.getByRole("searchbox", { name: new RegExp(t.page.searchLabel()) }),
      "Support server 02",
    );
    await waitFor(() =>
      expect(
        canvas.queryByRole("link", { name: tools[0].mcpServerName! }),
      ).not.toBeInTheDocument(),
    );
    await expect(
      canvas.getByRole("link", { name: tools[1].mcpServerName! }),
    ).toBeVisible();
  },
};
export const StatusFilter: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const page = within(canvasElement.ownerDocument.body);
    await canvas.findByRole("link", { name: tools[0].mcpServerName! });
    await userEvent.click(canvas.getByRole("button", { name: "Filters" }));
    await userEvent.click(
      page.getByRole("menuitem", { name: "Status Any status" }),
    );
    await userEvent.click(
      await page.findByRole("checkbox", { name: "Disabled" }),
    );
    await userEvent.keyboard("{Escape}{Escape}");
    await canvas.findByRole("link", { name: tools[1].mcpServerName! });
    await waitFor(() =>
      expect(
        canvas.queryByRole("link", { name: tools[0].mcpServerName! }),
      ).not.toBeInTheDocument(),
    );
    await expect(
      canvas.getByRole("link", { name: tools[1].mcpServerName! }),
    ).toBeVisible();
  },
};
export const DetailDrawer: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(
      await page.findByRole("link", { name: tools[0].mcpServerName! }),
    );
    await expect(
      await page.findByRole("heading", { name: tools[0].mcpServerName! }),
    ).toBeVisible();
    await expect(
      await page.findByText("https://tools.example.test/1/mcp"),
    ).toBeVisible();
  },
};
export const ServerWithSeveralTools: Story = {
  parameters: {
    msw: {
      handlers: {
        tools: [
          http.get("/api/studio/tools", () =>
            HttpResponse.json(
              ["lookup_user_by_email", "create_incident", "close_incident"].map(
                (toolName, index) => ({
                  ...tools[0],
                  id: `servicenow-${index + 1}`,
                  mcpServerName: "servicenow",
                  mcpUrl: "https://tools.example.test/servicenow/mcp",
                  toolCount: 1,
                  toolNames: [toolName],
                }),
              ),
            ),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const page = within(canvasElement.ownerDocument.body);
    await expect(
      await canvas.findAllByRole("link", { name: "servicenow" }),
    ).toHaveLength(1);
    await userEvent.click(canvas.getByRole("link", { name: "servicenow" }));
    const list = await page.findByRole("list", { name: "Tools" });
    await expect(within(list).getAllByRole("listitem")).toHaveLength(3);
  },
};
// BTGAI-3954: rows seeded by a database migration carry the migration's name as their owner.
export const MigrationSeededOwner: Story = {
  parameters: {
    msw: {
      handlers: {
        tools: [
          http.get("/api/studio/tools", () =>
            HttpResponse.json([
              {
                ...tools[0],
                id: "seeded-1",
                lastModifiedUser: "alembic_migration_script",
                mcpServerName: "servicenow",
                mcpUrl: "https://tools.example.test/servicenow/mcp",
              },
            ]),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const page = within(canvasElement.ownerDocument.body);
    await expect(await canvas.findByText("System")).toBeVisible();
    await expect(canvas.queryByText(/alembic/i)).not.toBeInTheDocument();
    await userEvent.click(canvas.getByRole("link", { name: "servicenow" }));
    await expect(
      await page.findByRole("heading", { name: "servicenow" }),
    ).toBeVisible();
    await expect(page.queryByText(/alembic/i)).not.toBeInTheDocument();
    await expect(page.getAllByText("System").length).toBeGreaterThan(1);
  },
};
export const KeyboardDismissal: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const trigger = await page.findByRole("link", {
      name: tools[0].mcpServerName!,
    });
    trigger.focus();
    await userEvent.keyboard("{Enter}");
    await page.findByRole("heading", { name: tools[0].mcpServerName! });
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(trigger).toHaveFocus());
  },
};
export const HealthLoading: Story = {
  ...DetailDrawer,
  parameters: {
    msw: {
      handlers: {
        health: [
          http.get("/api/studio/tools/healthcheck", async () => {
            await delay("infinite");
            return HttpResponse.json({});
          }),
        ],
      },
    },
  },
};
export const HealthFailure: Story = {
  ...DetailDrawer,
  parameters: {
    msw: {
      handlers: {
        health: [
          http.get("/api/studio/tools/healthcheck", () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
          ),
        ],
      },
    },
  },
};
export const MissingValues: Story = {
  parameters: {
    msw: {
      handlers: {
        tools: [
          http.get("/api/studio/tools", () =>
            HttpResponse.json([{ id: "minimal", name: "Minimal server" }]),
          ),
        ],
      },
    },
  },
};
export const LongContent: Story = {
  ...DetailDrawer,
  parameters: {
    msw: {
      handlers: {
        tools: [
          http.get("/api/studio/tools", () =>
            HttpResponse.json([
              {
                ...tools[0],
                toolNames: Array.from(
                  { length: 60 },
                  (_, i) => `employee_support_operation_${i}`,
                ),
              },
            ]),
          ),
        ],
      },
    },
  },
};
export const RegistrationUnavailable: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(
      await page.findByRole("button", { name: t.actions.register() }),
    );
    const dialog = await page.findByRole("dialog");
    await waitFor(() =>
      expect(within(dialog).getByText(t.dialog.description())).toBeVisible(),
    );
    await userEvent.click(
      within(dialog).getByRole("button", { name: t.dialog.close() }),
    );
    await waitFor(() =>
      expect(page.queryByRole("dialog")).not.toBeInTheDocument(),
    );
  },
};
