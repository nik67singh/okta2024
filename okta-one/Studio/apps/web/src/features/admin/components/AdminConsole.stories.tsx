import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, waitFor, within } from "storybook/test";
import { http, HttpResponse } from "msw";
import { AdminConsole } from "./AdminConsole";
import { adminTranslations as t } from "../translations";
import { policies, session } from "../../../../.storybook/fixtures";

const skill = (overrides: Record<string, unknown>) => ({
  created_at: "2026-09-01T12:00:00Z",
  owners: [
    {
      display_name: "Builder",
      email: "builder@example.test",
      status: "active",
      user_id: "owner-1",
    },
  ],
  skill_description: "Handles requests",
  updated_at: "2026-09-02T12:00:00Z",
  ...overrides,
});

const agents = [
  skill({ skill_id: "sales", skill_name: "sales", status: "active" }),
  skill({
    skill_id: "sales-clone",
    skill_name: "sales-clone",
    source_skill_id: "sales",
    source_skill_name: "sales",
    status: "draft",
  }),
  skill({
    skill_id: "legacy",
    skill_name: "legacy-agent",
    status: "deactivated",
  }),
];

const handlers = {
  agents: [http.get("/api/studio/skills", () => HttpResponse.json(agents))],
  superAdmins: [
    http.get("/api/studio/rbac/super-admins", () =>
      HttpResponse.json([
        {
          displayName: "Adam Hochman",
          email: session.user.email,
          grantedAt: "2026-09-01T12:00:00Z",
          grantedByEmail: "root@example.test",
          isSelf: true,
          status: "active",
          userId: "admin-1",
        },
        {
          displayName: "Second Admin",
          email: "second@example.test",
          grantedAt: "2026-09-10T12:00:00Z",
          grantedByEmail: session.user.email,
          isSelf: false,
          status: "active",
          userId: "admin-2",
        },
      ]),
    ),
  ],
  owners: [
    http.get("/api/studio/rbac/entities/skill/:id/owners", () =>
      HttpResponse.json([
        {
          displayName: "Builder",
          email: "builder@example.test",
          isSelf: false,
          status: "active",
          userId: "owner-1",
        },
      ]),
    ),
  ],
};

const meta = {
  title: "Studio/Admin/Super Admin console",
  component: AdminConsole,
  parameters: {
    a11y: { test: "error" },
    msw: { handlers },
  },
} satisfies Meta<typeof AdminConsole>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Lifecycle: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await canvas.findByRole("link", { name: "sales" });
    await expect(
      canvas.getByRole("tab", { name: t.tabs.lifecycle() }),
    ).toHaveAttribute("aria-selected", "true");
  },
};

export const ConfirmDeactivate: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const canvas = within(canvasElement);
    await canvas.findByRole("link", { name: "sales" });
    await userEvent.click(
      canvas.getByRole("button", { name: t.common.actionsAriaLabel("sales") }),
    );
    await userEvent.click(
      await page.findByRole("menuitem", {
        name: t.lifecycle.actions.deactivate(),
      }),
    );
    await expect(
      await page.findByRole("dialog", {
        name: t.lifecycle.deactivate.title("sales"),
      }),
    ).toBeVisible();
  },
};

export const SuperAdmins: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("tab", { name: t.tabs.superAdmins() }),
    );
    await canvas.findByText(/Second Admin/);
    // You cannot remove yourself.
    await waitFor(() =>
      expect(
        canvas.getAllByRole("button", { name: t.superAdmins.revoke() })[0],
      ).toBeDisabled(),
    );
  },
};

export const AgentOwners: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("tab", { name: t.tabs.owners() }),
    );
    await expect(canvas.getByText(t.owners.chooseAgent())).toBeVisible();
  },
};

export const NotASuperAdmin: Story = {
  parameters: {
    msw: {
      handlers: {
        ...handlers,
        access: [
          http.get("/api/rbac/access", () =>
            HttpResponse.json({
              email: session.user.email,
              isSuperAdmin: false,
              ownership: {},
              policies,
            }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole("alert")).toHaveTextContent(
      t.denied.title(),
    );
    await expect(canvas.queryByRole("tab")).not.toBeInTheDocument();
  },
};
