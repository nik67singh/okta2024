import type { Meta, StoryObj } from "@storybook/nextjs";
import { fn } from "storybook/test";

import { DigitalCoworkerDrawer } from "./DigitalCoworkerDrawer";

const coworker = {
  capabilities: [
    "Answer HR questions",
    "Update profile and benefits",
    "Create or track HR tickets",
  ],
  category_name: "People",
  created_at: "2026-10-19T00:00:00Z",
  display_name: "Poppy",
  display_order: 1,
  has_logo: false,
  id: "72e352a7-1957-4b53-9336-ced9c67f147d",
  skill_count: 4,
  slug: "poppy",
  status: "active" as const,
  subtitle: "Department: People Ops",
  updated_at: "2026-10-19T00:00:00Z",
};

const meta = {
  title: "Studio/Digital Coworkers/Drawer",
  component: DigitalCoworkerDrawer,
  args: {
    coworker: null,
    isOpen: true,
    onClose: fn(),
    onSaved: fn(),
  },
  parameters: {
    a11y: { test: "error" },
    nextjs: { appDirectory: true },
  },
} satisfies Meta<typeof DigitalCoworkerDrawer>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Create: Story = {};

export const Edit: Story = {
  args: { coworker },
};
