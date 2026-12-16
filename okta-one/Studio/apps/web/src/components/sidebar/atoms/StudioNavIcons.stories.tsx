import type { Meta, StoryObj } from "@storybook/nextjs";

import {
  DashboardNavIcon,
  DatabaseNavIcon,
  ExpertAgentsNavIcon,
  ObservabilityNavIcon,
  QuickStartGuideNavIcon,
  TestAndEvalNavIcon,
  ToolsNavIcon,
} from "./StudioNavIcons";

const navIcons = [
  { Icon: DashboardNavIcon, name: "Dashboard" },
  { Icon: ExpertAgentsNavIcon, name: "Coworker Skills" },
  { Icon: ToolsNavIcon, name: "Tools" },
  { Icon: DatabaseNavIcon, name: "Data" },
  { Icon: TestAndEvalNavIcon, name: "Chat and evals" },
  { Icon: ObservabilityNavIcon, name: "Observability" },
  { Icon: QuickStartGuideNavIcon, name: "Quick start guide" },
];

const meta = {
  title: "Common/Navigation/Nav icons",
  parameters: { a11y: { test: "error" } },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

export const AllIcons: Story = {
  render: () => (
    <ul
      style={{
        display: "flex",
        gap: 24,
        listStyle: "none",
        margin: 0,
        padding: 0,
      }}
    >
      {navIcons.map(({ Icon, name }) => (
        <li
          key={name}
          style={{ alignItems: "center", display: "flex", gap: 8 }}
        >
          <Icon />
          {name}
        </li>
      ))}
    </ul>
  ),
};
