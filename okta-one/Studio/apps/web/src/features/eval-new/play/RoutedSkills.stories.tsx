import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { Conversation, type Message } from "@okta-one/conversation";

const response = (id: string, routedSkills: string[]): Message => ({
  id,
  role: "ai",
  content: "Here is what I found for your question.",
  timestamp: "2026-01-01T00:00:01Z",
  routed_skill: routedSkills[0],
  routed_skills: routedSkills,
});

function Example({ skills }: { skills: string[] }) {
  return (
    <main style={{ maxWidth: 560 }}>
      <Conversation
        thread={{
          id: "t1",
          title: "Routed skills",
          messages: [response("ai-1", skills)],
        }}
        showRoutedSkill
        onFeedbackSubmit={async () => {}}
      />
    </main>
  );
}

const meta = {
  title: "Studio/Evaluation/RoutedSkills",
  component: Example,
  parameters: { a11y: { test: "error" } },
} satisfies Meta<typeof Example>;
export default meta;
type Story = StoryObj<typeof meta>;

export const OneSkill: Story = {
  args: { skills: ["Benefits advisor"] },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("Routed skill")).toBeVisible();
    await expect(canvas.queryByText(/^\+\d+$/)).toBeNull();
  },
};

export const TwoSkills: Story = {
  args: { skills: ["Pops", "Expense"] },
};

export const ManySkills: Story = {
  args: {
    skills: [
      "Benefits advisor",
      "Expense",
      "Pops",
      "Travel",
      "Legal escalation",
      "Payroll",
      "IT support",
      "Procurement",
      "Security",
      "Workday lookup",
      "Facilities",
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("+8")).toBeVisible();
    await userEvent.hover(canvas.getByRole("group", { name: /Routed skills/ }));
  },
};

export const LongNames: Story = {
  args: {
    skills: [
      "Global mobility and international assignment benefits advisor",
      "Employee relations case management and escalation",
      "Expense",
      "Payroll",
    ],
  },
};
