import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within } from "storybook/test";
import { delay, http, HttpResponse } from "msw";

import { agents } from "../../../../.storybook/fixtures";
import type { OktaOneHistoryMessage } from "@/lib/oktaOneApi";
import { ReviewerChatContent } from "./PlayWithAgents";

const THREAD_ID = "01a182f5-313c-7532-9158-9d0485b262cd";

const thread = {
  thread_id: THREAD_ID,
  created_at: "2026-10-28T10:00:00Z",
  updated_at: "2026-10-28T11:00:00Z",
  title: "UK mileage reimbursement",
  title_status: "ready",
  metadata: {
    user_sub: "storybook-reviewer",
    channel: "web",
    pinned_skill_ids: [agents[0].skill_id, agents[1].skill_id],
  },
};

const loadedMessages: OktaOneHistoryMessage[] = [
  {
    id: "question-1",
    role: "human",
    content: "What is the UK mileage reimbursement rate?",
    timestamp: "2026-10-28T10:59:00Z",
  },
  {
    id: "answer-1",
    role: "ai",
    content:
      "The standard mileage rate depends on the vehicle type and distance travelled.",
    timestamp: "2026-10-28T11:00:00Z",
    routed_skill: agents[0].skill_name,
    routed_skills: [agents[0].skill_name, agents[1].skill_name],
    thinking_steps: [
      { node: "router", text: "Identifying the relevant policy" },
      { node: "responder", text: "Preparing the reimbursement guidance" },
    ],
    source_list: [
      {
        title: "UK travel and expenses policy",
        uri: "https://example.test/policies/uk-travel",
      },
    ],
  },
];

function reviewerHandlers({
  messages = loadedMessages,
  threads = [thread],
}: {
  messages?: OktaOneHistoryMessage[];
  threads?: (typeof thread)[];
} = {}) {
  return [
    http.get("/api/okta-one/auth/me", () =>
      HttpResponse.json({
        user: {
          sub: "storybook-reviewer",
          email: "reviewer@example.test",
          name: "Story Reviewer",
        },
      }),
    ),
    http.get("/api/okta-one/langgraph/threads", () =>
      HttpResponse.json({ threads }),
    ),
    http.get("/api/okta-one/langgraph/threads/:threadId/history", () =>
      HttpResponse.json({ messages }),
    ),
    http.get("/api/okta-one/v2/langgraph/threads/:threadId/interrupt", () =>
      HttpResponse.json(null),
    ),
    http.post("/api/studio/eval/feedback", () =>
      HttpResponse.json({
        feedback_id: "00000000-0000-4000-8000-000000000099",
        status: "saved",
      }),
    ),
  ];
}

const meta = {
  title: "Studio/Evaluation/ReviewerChat",
  component: ReviewerChatContent,
  tags: ["reviewer-chat"],
  parameters: {
    a11y: { test: "error" },
    layout: "fullscreen",
    nextjs: { navigation: { pathname: "/" } },
    msw: { handlers: { reviewerChat: reviewerHandlers({ threads: [] }) } },
  },
} satisfies Meta<typeof ReviewerChatContent>;

export default meta;
type Story = StoryObj<typeof meta>;

export const FreshChat: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByText("Start testing shared skills"),
    ).toBeVisible();
    await expect(
      canvas.getByRole("textbox", { name: "Message input" }),
    ).toBeEnabled();
  },
};

export const LoadedConversation: Story = {
  parameters: {
    nextjs: { navigation: { pathname: `/thread/${THREAD_ID}` } },
    msw: { handlers: { reviewerChat: reviewerHandlers() } },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const page = within(canvasElement.ownerDocument.body);
    await expect(
      await canvas.findByRole("heading", {
        name: "UK mileage reimbursement",
      }),
    ).toBeVisible();
    await expect(canvas.getByText("Routed coworker skill")).toBeVisible();
    await userEvent.hover(canvas.getByRole("button", { name: "1 source" }));
    await expect(page.getByText("UK travel and expenses policy")).toBeVisible();
  },
};

export const LoadingConversation: Story = {
  parameters: {
    nextjs: { navigation: { pathname: `/thread/${THREAD_ID}` } },
    msw: {
      handlers: {
        reviewerChat: [
          http.get("/api/okta-one/langgraph/threads", async () => {
            await delay("infinite");
            return HttpResponse.json({ threads: [] });
          }),
          ...reviewerHandlers(),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByRole("status", {
        name: "Loading chat",
      }),
    ).toBeVisible();
  },
};

export const NoTestableSkills: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: [
          http.get("/api/studio/skills", () =>
            HttpResponse.json(
              agents.map((agent) => ({ ...agent, status: "pending" })),
            ),
          ),
        ],
        reviewerChat: reviewerHandlers({ threads: [] }),
      },
    },
  },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement).findByText(
        "No coworker skills available for testing",
      ),
    ).toBeVisible();
  },
};

export const MisrouteWithoutRoutedSkill: Story = {
  parameters: {
    nextjs: { navigation: { pathname: `/thread/${THREAD_ID}` } },
    msw: {
      handlers: {
        reviewerChat: reviewerHandlers({
          messages: loadedMessages.map((message) =>
            message.role === "ai"
              ? {
                  ...message,
                  routed_skill: undefined,
                  routed_skills: undefined,
                }
              : message,
          ),
        }),
      },
    },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(
      await page.findByRole("button", { name: "Thumbs down" }),
    );
    const option = await page.findByRole("radio", {
      name: "Misrouted to wrong coworker skill",
    });
    await expect(option).toBeEnabled();
    await userEvent.click(option);
    const correctSkillPicker = page.getByRole("button", {
      name: /Correct skill/i,
    });
    await expect(correctSkillPicker).toBeInTheDocument();
    await expect(correctSkillPicker).toBeEnabled();
  },
};
