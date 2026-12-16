import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { http, HttpResponse } from "msw";
import { GenerateSkillsWizard } from ".";
const meta = {
  title: "Studio/Coworker Skills/Generation",
  component: GenerateSkillsWizard,
  parameters: { a11y: { test: "error" } },
} satisfies Meta<typeof GenerateSkillsWizard>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Requirements: Story = {};
export const GeneratedReview: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(
      canvas.getByRole("textbox"),
      "An agent to help employees find support policies and reset their passwords.",
    );
    await userEvent.click(
      canvas.getByRole("button", { name: /Generate coworker skills/i }),
    );
    await expect(
      await canvas.findByText("Generated support agent"),
    ).toBeVisible();
  },
};
export const ApiError: Story = {
  parameters: {
    msw: {
      handlers: {
        generation: [
          http.get("/api/fastapi/expert-agents", () => HttpResponse.json([])),
          http.post("/api/fastapi/expert-agents/generate", () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(
      canvas.getByRole("textbox"),
      "Help employees with support.",
    );
    await userEvent.click(
      canvas.getByRole("button", { name: /Generate coworker skills/i }),
    );
    await expect(
      await canvas.findByText("Generation failed. Please try again."),
    ).toBeVisible();
  },
};
