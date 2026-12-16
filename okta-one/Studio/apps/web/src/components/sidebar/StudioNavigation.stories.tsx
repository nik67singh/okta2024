import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { getRouter } from "@storybook/nextjs/navigation.mock";
import { http, HttpResponse } from "msw";
import { Box } from "@okta/odyssey-react-mui";
import { StudioSideNav } from "./organisms/StudioSideNav";
import { StudioUserFooter } from "./molecules/StudioUserFooter";
import { StudioLogo } from "./atoms/StudioLogo";
import { ProfileAvatar } from "./atoms/ProfileAvatar";
import { sidebarTranslations as t } from "./translations";
const meta = {
  title: "Common/Navigation",
  parameters: {
    a11y: { test: "error" },
    nextjs: { appDirectory: true, navigation: { pathname: "/datasets" } },
  },
  decorators: [
    (Story) => (
      <Box sx={{ minHeight: "100vh" }}>
        <Story />
      </Box>
    ),
  ],
} satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;
export const Expanded: Story = { render: () => <StudioSideNav /> };
export const Collapsed: Story = {
  ...Expanded,
  parameters: { collapsed: true },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    // Nested pages live in the expanded nav; their group's icon stands in for them.
    await expect(
      canvas.queryByRole("link", { name: t.nav.datasets() }),
    ).not.toBeInTheDocument();
    await expect(
      await canvas.findByRole("link", { name: t.nav.testAndEval() }),
    ).toHaveAttribute("aria-current", "true");
    await userEvent.click(
      canvas.getByRole("button", { name: t.rail.expand() }),
    );
    const collapse = await canvas.findByRole("button", {
      name: "Close navigation",
    });
    await expect(collapse).toHaveFocus();
    // End collapsed: the test runner's axe audit runs after play, and should cover the rail.
    await userEvent.click(collapse);
    await expect(
      await canvas.findByRole("button", { name: t.rail.expand() }),
    ).toHaveFocus();
  },
};
export const CollapseAndExpand: Story = {
  ...Expanded,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("button", { name: "Close navigation" }),
    );
    await userEvent.click(
      await canvas.findByRole("button", { name: "Open navigation" }),
    );
    await expect(
      await canvas.findByRole("button", { name: "Close navigation" }),
    ).toBeVisible();
  },
};
export const Restricted: Story = {
  ...Expanded,
  parameters: {
    msw: {
      handlers: {
        access: [
          http.get("/api/rbac/access", () =>
            HttpResponse.json({
              isSuperAdmin: false,
              email: "viewer@example.test",
              ownership: {},
            }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).queryByRole("link", { name: t.nav.testUdpRag() }),
    ).not.toBeInTheDocument();
  },
};
export const LogoNavigation: Story = {
  ...Expanded,
  play: async ({ canvasElement }) => {
    await userEvent.click(
      within(canvasElement).getByRole("link", { name: t.logo.home() }),
    );
    await expect(getRouter().push).toHaveBeenCalledWith("/");
  },
};
export const KeyboardNavigation: Story = {
  ...Expanded,
  play: async ({ canvasElement }) => {
    const tools = within(canvasElement).getByRole("link", {
      name: t.nav.tools(),
    });
    tools.focus();
    await userEvent.keyboard("{Enter}");
    await expect(getRouter().push).toHaveBeenCalledWith("/tools");
  },
};
export const Branding: Story = { render: () => <StudioLogo /> };
export const Avatars: Story = {
  render: () => (
    <Box sx={{ display: "flex", gap: 2, p: 3 }}>
      <ProfileAvatar initials="SB" />
      <ProfileAvatar initials="A" />
      <ProfileAvatar initials="?" />
    </Box>
  ),
};
export const UserFooter: Story = {
  render: () => (
    <Box sx={{ width: 280 }}>
      <StudioUserFooter
        isAuthenticated
        user={{
          id: "storybook-builder",
          email: "builder@example.test",
          displayName: "Story Builder",
        }}
        signIn={async () => ({ user: null, session: null, error: null })}
        signOut={async () => ({ error: null })}
      />
    </Box>
  ),
};
export const SignedOutFooter: Story = {
  render: () => (
    <Box sx={{ width: 280 }}>
      <StudioUserFooter
        isAuthenticated={false}
        user={null}
        signIn={async () => ({ user: null, session: null, error: null })}
        signOut={async () => ({ error: null })}
      />
    </Box>
  ),
};
