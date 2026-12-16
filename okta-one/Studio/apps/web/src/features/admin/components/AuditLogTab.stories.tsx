import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, within } from "storybook/test";
import { http, HttpResponse } from "msw";
import { AuditLogTab } from "./AuditLogTab";
import { getAuditActionLabel } from "../audit-log-format";
import { adminTranslations as t } from "../translations";

const agents = [
  {
    created_at: "2026-09-01T12:00:00Z",
    owners: [],
    skill_description: "Handles requests",
    skill_id: "sales",
    skill_name: "sales",
    status: "active",
    updated_at: "2026-09-02T12:00:00Z",
  },
];

const entries = [
  {
    action: "skill.update",
    audit_id: 3,
    changed_at: "2026-10-20T15:30:00Z",
    changed_by: "builder@example.test",
    changes: {
      description: { from: "Old", to: "Handles requests" },
      system_prompt: { changed: true },
    },
    skill_id: "sales",
    skill_name: "sales",
  },
  {
    action: "skill_tool.add",
    audit_id: 2,
    changed_at: "2026-10-19T09:00:00Z",
    changed_by: "builder@example.test",
    changes: { tools: { added: ["search"], removed: [] } },
    skill_id: "sales",
    skill_name: "sales",
  },
  {
    action: "skill.create",
    audit_id: 1,
    changed_at: "2026-10-18T09:00:00Z",
    changed_by: "admin@example.test",
    changes: {},
    skill_id: "sales",
    skill_name: "sales",
  },
];

const agentsHandler = [
  http.get("/api/studio/skills", () => HttpResponse.json(agents)),
];

const meta = {
  title: "Studio/Admin/Audit log",
  component: AuditLogTab,
  parameters: {
    a11y: { test: "error" },
    msw: {
      handlers: {
        agents: agentsHandler,
        auditLog: [
          http.get("/api/studio/skills/audit-log", () =>
            HttpResponse.json({ items: entries, next_cursor: null }),
          ),
        ],
      },
    },
  },
} satisfies Meta<typeof AuditLogTab>;
export default meta;
type Story = StoryObj<typeof meta>;

export const WithChanges: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByText(getAuditActionLabel("skill.update")),
    ).toBeVisible();
    await expect(
      canvas.getByText(t.auditLog.changes.changed("system_prompt")),
    ).toBeVisible();
  },
};

export const HasOlderChanges: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: agentsHandler,
        auditLog: [
          http.get("/api/studio/skills/audit-log", () =>
            HttpResponse.json({ items: entries, next_cursor: 1 }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByRole("button", { name: t.auditLog.loadMore() }),
    ).toBeEnabled();
  },
};

export const Empty: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: agentsHandler,
        auditLog: [
          http.get("/api/studio/skills/audit-log", () =>
            HttpResponse.json({ items: [], next_cursor: null }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByText(t.auditLog.emptyTitle()),
    ).toBeVisible();
  },
};

export const LoadError: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: agentsHandler,
        auditLog: [
          http.get("/api/studio/skills/audit-log", () =>
            HttpResponse.json({ detail: "boom" }, { status: 500 }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByText(t.common.loadError())).toBeVisible();
  },
};
