import type { ReactNode } from "react";
import type { Meta, StoryObj } from "@storybook/react";
import { delay, http, HttpResponse } from "msw";
import { Box } from "@okta/odyssey-react-mui";

import { Dashboard } from "./Dashboard";
import { MyStatusWidget } from "./MyStatus";
import { QuickActionsWidget } from "./QuickActions";

const overview = {
  coworkerSkills: {
    error: null,
    statuses: { Active: 7, Pending: 7, Draft: 7, Staging: 3, Failed: 2 },
    total: 26,
  },
  dataSources: {
    error: null,
    statuses: { Active: 7, Pending: 4, Draft: 7, Failed: 1 },
    total: 19,
  },
  experiments: {
    error: null,
    statuses: { Passed: 7, Failed: 4 },
    total: 11,
  },
  tools: {
    error: null,
    statuses: { Active: 7, Pending: 4, Draft: 7 },
    total: 18,
  },
};

const meta = {
  component: Dashboard,
  parameters: {
    layout: "fullscreen",
    msw: {
      handlers: [
        http.get("/api/studio/dashboard/overview", ({ request }) => {
          const section = new URL(request.url).searchParams.get("section");
          return HttpResponse.json(
            section
              ? { [section]: overview[section as keyof typeof overview] }
              : overview,
          );
        }),
      ],
    },
  },
  title: "Studio/Dashboard/Dashboard",
} satisfies Meta<typeof Dashboard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

export const Loading: Story = {
  parameters: {
    msw: {
      handlers: [
        http.get("/api/studio/dashboard/overview", async () => {
          await delay("infinite");
          return HttpResponse.json(overview);
        }),
      ],
    },
  },
};

function WidgetPreview({ children }: { children: ReactNode }) {
  return (
    <Box
      sx={{
        backgroundColor: "#f5f6f8",
        minBlockSize: "100vh",
        padding: 4,
      }}
    >
      <Box sx={{ marginInline: "auto", maxInlineSize: "76rem" }}>
        {children}
      </Box>
    </Box>
  );
}

export const QuickActionsOnly: Story = {
  render: () => (
    <WidgetPreview>
      <QuickActionsWidget />
    </WidgetPreview>
  ),
};

export const MyStatusOnly: Story = {
  render: () => (
    <WidgetPreview>
      <MyStatusWidget />
    </WidgetPreview>
  ),
};
