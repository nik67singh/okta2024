import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, within } from "storybook/test";
import { http, HttpResponse } from "msw";
import { ConnectOktaResources } from ".";

const ME_PATH = "/api/okta-one/auth/me";

const meta = {
  title: "Studio/Connections/ConnectOktaResources",
  component: ConnectOktaResources,
  // A real redirect would navigate the Storybook frame away.
  args: { autoConnect: false },
  parameters: {
    a11y: { test: "error" },
    msw: {
      handlers: {
        oktaOne: [
          http.get(ME_PATH, () =>
            HttpResponse.json(
              { error: "okta_one_session_missing" },
              { status: 428 },
            ),
          ),
        ],
      },
    },
  },
} satisfies Meta<typeof ConnectOktaResources>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Disconnected: Story = {
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole("button", {
        name: "Connect Okta One Coworker Skills for coworker skill delegation",
      }),
    ).toBeEnabled();
  },
};

/** Where okta-one's agent login is not deployed, the connect route sends the
 * page back with this result, and the Okta One Web sign-in is offered. */
export const AgentLoginUnavailable: Story = {
  beforeEach: () => {
    const { pathname, search } = window.location;
    const params = new URLSearchParams(search);
    params.set("okta_one", "error");
    params.set("okta_one_reason", "agent_login_unavailable");
    window.history.replaceState(null, "", `${pathname}?${params.toString()}`);
  },
  play: async ({ canvasElement }) => {
    const link = await within(canvasElement).findByRole("link", {
      name: "Sign in to Okta One in a new tab to connect coworker skills",
    });
    await expect(link).toHaveAttribute("target", "_blank");
  },
};

export const Connected: Story = {
  parameters: {
    msw: {
      handlers: {
        oktaOne: [
          http.get(ME_PATH, () =>
            HttpResponse.json({ user: { email: "storybook@okta.com" } }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole("status"),
    ).toHaveTextContent("Connected to Dex");
  },
};
