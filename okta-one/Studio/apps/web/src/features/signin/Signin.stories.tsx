import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, within } from "storybook/test";
import SigninInterface from ".";

const meta = {
  title: "Studio/Signin",
  component: SigninInterface,
  parameters: {
    a11y: { test: "error" },
    nextjs: {
      navigation: { pathname: "/signin", query: { returnTo: "/datasets" } },
    },
  },
} satisfies Meta<typeof SigninInterface>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole("button", {
        name: "Continue with Okta",
      }),
    ).toBeEnabled();
  },
};
