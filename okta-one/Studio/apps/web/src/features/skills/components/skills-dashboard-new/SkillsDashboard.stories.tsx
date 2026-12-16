import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within, waitFor } from "storybook/test";
import { getRouter } from "@storybook/nextjs/navigation.mock";
import { http, HttpResponse, delay } from "msw";
import { SkillsDashboard } from ".";
import {
  collisions,
  expertAgent,
  expertAgents,
} from "../../../../../tests/fixtures/studio-features";
import { expertAgentHandlers } from "../../../../../.storybook/feature-handlers";

const meta = {
  title: "Studio/Coworker Skills/Listing",
  component: SkillsDashboard,
  parameters: {
    a11y: { test: "error" },
    nextjs: {
      appDirectory: true,
      navigation: { pathname: "/coworker-skills" },
    },
    msw: { handlers: expertAgentHandlers },
  },
} satisfies Meta<typeof SkillsDashboard>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Populated: Story = {};
export const Loading: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: [
          http.get("/api/studio/skills", async () => {
            await delay("infinite");
            return HttpResponse.json([]);
          }),
        ],
      },
    },
  },
};
export const Empty: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: [http.get("/api/studio/skills", () => HttpResponse.json([]))],
      },
    },
  },
};
export const ApiError: Story = {
  parameters: {
    msw: {
      handlers: {
        agents: [
          http.get("/api/studio/skills", () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
          ),
        ],
      },
    },
  },
};
export const Restricted: Story = {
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
};
export const OpenAgent: Story = {
  play: async ({ canvasElement }) => {
    await userEvent.click(
      await within(canvasElement).findByRole("link", {
        name: expertAgent.skill_name,
      }),
    );
    await expect(getRouter().push).toHaveBeenCalledWith(
      `/coworker-skills/${expertAgent.skill_id}`,
      { scroll: false },
    );
  },
};
export const Pagination: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await canvas.findByRole("link", { name: expertAgent.skill_name });
    await userEvent.click(canvas.getByRole("button", { name: "Next page" }));
    await expect(
      await canvas.findByRole("link", { name: expertAgents[10].skill_name }),
    ).toBeVisible();
  },
};
export const FilterAndSort: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const page = within(canvasElement.ownerDocument.body);
    await canvas.findByRole("link", { name: expertAgent.skill_name });
    await userEvent.click(
      canvas.getByRole("button", {
        name: "Sort by coworker skill name ascending",
      }),
    );
    await expect(
      canvas.getByRole("columnheader", { name: /COWORKER SKILL NAME/i }),
    ).toHaveAttribute("aria-sort", "ascending");
    await userEvent.click(canvas.getByRole("button", { name: "Filters" }));
    await userEvent.click(
      page.getByRole("menuitem", { name: "Status Any status" }),
    );
    await userEvent.click(await page.findByRole("checkbox", { name: "Draft" }));
    await userEvent.keyboard("{Escape}{Escape}");
    await canvas.findByRole("link", { name: expertAgent.skill_name });
    await waitFor(() =>
      expect(
        canvas.queryByRole("link", { name: expertAgents[1].skill_name }),
      ).not.toBeInTheDocument(),
    );
    await expect(
      canvas.getByRole("link", { name: expertAgent.skill_name }),
    ).toBeVisible();
  },
};
export const DetailDrawer: Story = {
  parameters: {
    nextjs: {
      navigation: {
        pathname: `/coworker-skills/${expertAgent.skill_id}`,
        segments: [["skill_id", expertAgent.skill_id]],
      },
    },
  },
  play: async ({ canvasElement }) => {
    await expect(
      await within(canvasElement.ownerDocument.body).findByRole("dialog"),
    ).toBeVisible();
  },
};
export const DrawerLoading: Story = {
  ...DetailDrawer,
  parameters: {
    ...DetailDrawer.parameters,
    msw: {
      handlers: {
        agentDetails: [
          http.get(`/api/studio/skills/${expertAgent.skill_id}`, async () => {
            await delay("infinite");
            return HttpResponse.json(expertAgent);
          }),
        ],
      },
    },
  },
};
export const DrawerError: Story = {
  ...DetailDrawer,
  parameters: {
    ...DetailDrawer.parameters,
    msw: {
      handlers: {
        agentDetails: [
          http.get(`/api/studio/skills/${expertAgent.skill_id}`, () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
          ),
        ],
      },
    },
  },
};
export const DrawerFailed: Story = {
  ...DetailDrawer,
  parameters: {
    ...DetailDrawer.parameters,
    msw: {
      handlers: {
        agentDetails: [
          http.get(`/api/studio/skills/${expertAgent.skill_id}`, () =>
            HttpResponse.json({ ...expertAgent, status: "failed" }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const dialog = await within(canvasElement.ownerDocument.body).findByRole(
      "dialog",
    );
    await expect(
      await within(dialog).findByText(/we can't activate your coworker skill/),
    ).toBeVisible();
    await expect(
      within(dialog).getByRole("link", { name: "okta-one-studio" }),
    ).toHaveAttribute(
      "href",
      "https://okta.enterprise.slack.com/archives/C0C9PCGGLAV",
    );
  },
};
export const DrawerLongContent: Story = {
  ...DetailDrawer,
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const dialog = await page.findByRole("dialog");
    await expect(
      await within(dialog).findByText(
        /Employee support policies and procedures/,
      ),
    ).toBeVisible();
  },
  parameters: {
    ...DetailDrawer.parameters,
    msw: {
      handlers: {
        agents: [
          http.get("/api/studio/skills", () =>
            HttpResponse.json([
              {
                ...expertAgent,
                skill_description:
                  "Employee support policies and procedures. ".repeat(60),
              },
            ]),
          ),
        ],
        agentDetails: [
          http.get(`/api/studio/skills/${expertAgent.skill_id}`, () =>
            HttpResponse.json({
              ...expertAgent,
              skill_description:
                "Employee support policies and procedures. ".repeat(60),
            }),
          ),
        ],
      },
    },
  },
};
const startMoveToStaging = async (canvasElement: HTMLElement) => {
  const canvas = within(canvasElement);
  const page = within(canvasElement.ownerDocument.body);
  await canvas.findByRole("link", { name: expertAgent.skill_name });
  const [moveToStaging] = canvas.getAllByRole("button", {
    name: "Move to staging",
  });
  await userEvent.click(moveToStaging);
  await userEvent.click(
    await page.findByRole("button", { name: "Check and move to staging" }),
  );
  return page;
};
const moveToStagingHandlers = (
  checkCollisions: Parameters<typeof http.post>[1],
) => ({
  agentDetails: [
    http.get(`/api/studio/skills/${expertAgent.skill_id}`, () =>
      HttpResponse.json(expertAgent),
    ),
  ],
  agentMutations: [
    http.post("/api/studio/skills/check-collisions", checkCollisions),
    http.put("/api/studio/skills/:id", async ({ request }) =>
      HttpResponse.json({
        ...expertAgent,
        ...((await request.json()) as object),
      }),
    ),
  ],
});
export const MoveToStagingChecking: Story = {
  parameters: {
    msw: {
      handlers: moveToStagingHandlers(async () => {
        await delay("infinite");
        return HttpResponse.json({});
      }),
    },
  },
  play: async ({ canvasElement }) => {
    const page = await startMoveToStaging(canvasElement);
    await expect(
      await page.findByText(
        "Checking for utterance collisions. This can take up to a minute, so keep this window open.",
      ),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Checking…" }),
    ).toBeDisabled();
  },
};
export const MoveToStagingCollision: Story = {
  parameters: {
    msw: {
      handlers: moveToStagingHandlers(() => HttpResponse.json(collisions)),
    },
  },
  play: async ({ canvasElement }) => {
    const page = await startMoveToStaging(canvasElement);
    await expect(
      await page.findByText("Can't move to staging: utterance collision found"),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: "okta-one-studio" }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Run utterance collision" }),
    ).toBeVisible();
  },
};
export const MoveToStagingSuccess: Story = {
  parameters: {
    msw: {
      handlers: moveToStagingHandlers(() =>
        HttpResponse.json({ ...collisions, utterance_collisions: [] }),
      ),
    },
  },
  play: async ({ canvasElement }) => {
    const page = await startMoveToStaging(canvasElement);
    await expect(
      await page.findByText(`${expertAgent.skill_name} moved to staging.`),
    ).toBeVisible();
  },
};
const stagingAgent = { ...expertAgent, status: "staging" };
const submitForReviewHandlers = (
  checkCollisions: Parameters<typeof http.post>[1],
) => ({
  ...moveToStagingHandlers(checkCollisions),
  agents: [
    http.get("/api/studio/skills", () => HttpResponse.json([stagingAgent])),
  ],
  agentDetails: [
    http.get(`/api/studio/skills/${expertAgent.skill_id}`, () =>
      HttpResponse.json(stagingAgent),
    ),
  ],
});
const startSubmitForReview = async (canvasElement: HTMLElement) => {
  const canvas = within(canvasElement);
  const page = within(canvasElement.ownerDocument.body);
  await canvas.findByRole("link", { name: expertAgent.skill_name });
  const [submitForReview] = canvas.getAllByRole("button", {
    name: "Submit for review",
  });
  await userEvent.click(submitForReview);
  await userEvent.click(
    await page.findByRole("button", { name: "Check and submit for review" }),
  );
  return page;
};
export const SubmitForReviewChecking: Story = {
  parameters: {
    msw: {
      handlers: submitForReviewHandlers(async () => {
        await delay("infinite");
        return HttpResponse.json({});
      }),
    },
  },
  play: async ({ canvasElement }) => {
    const page = await startSubmitForReview(canvasElement);
    await expect(
      await page.findByText(
        "Checking for utterance collisions. This can take up to a minute, so keep this window open.",
      ),
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Cancel" })).toBeDisabled();
  },
};
export const SubmitForReviewCollision: Story = {
  parameters: {
    msw: {
      handlers: submitForReviewHandlers(() => HttpResponse.json(collisions)),
    },
  },
  play: async ({ canvasElement }) => {
    const page = await startSubmitForReview(canvasElement);
    await expect(
      await page.findByText(
        "Can't submit for review: utterance collision found",
      ),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: "okta-one-studio" }),
    ).toBeVisible();
    await expect(
      page.queryByRole("button", { name: "Run utterance collision" }),
    ).not.toBeInTheDocument();
  },
};
export const SubmitForReviewSuccess: Story = {
  parameters: {
    msw: {
      handlers: submitForReviewHandlers(() =>
        HttpResponse.json({ ...collisions, utterance_collisions: [] }),
      ),
    },
  },
  play: async ({ canvasElement }) => {
    const page = await startSubmitForReview(canvasElement);
    await expect(
      await page.findByText(`${expertAgent.skill_name} submitted for review.`),
    ).toBeVisible();
  },
};
const cloneConflictMutations = (status: string) => [
  http.post("/api/studio/skills/check-collisions", () =>
    HttpResponse.json({ ...collisions, utterance_collisions: [] }),
  ),
  http.put("/api/studio/skills/:id", () =>
    HttpResponse.json(
      {
        detail: {
          code: "SKILL_CLONE_SAME_STATUS",
          message: `Related Skill is already in ${status}.`,
          conflicting_skill_name: "Related Skill",
        },
      },
      { status: 409 },
    ),
  ),
];
export const MoveToStagingCloneConflict: Story = {
  parameters: {
    msw: {
      handlers: {
        ...moveToStagingHandlers(() => HttpResponse.json(collisions)),
        agentMutations: cloneConflictMutations("staging"),
      },
    },
  },
  play: async ({ canvasElement }) => {
    const page = await startMoveToStaging(canvasElement);
    await expect(
      await page.findByText(
        "Can't move to staging: Related Skill is already in staging",
      ),
    ).toBeVisible();
  },
};
export const SubmitForReviewCloneConflict: Story = {
  parameters: {
    msw: {
      handlers: {
        ...submitForReviewHandlers(() => HttpResponse.json(collisions)),
        agentMutations: cloneConflictMutations("pending"),
      },
    },
  },
  play: async ({ canvasElement }) => {
    const page = await startSubmitForReview(canvasElement);
    await expect(
      await page.findByText(
        "Can't submit for review: Related Skill is already pending",
      ),
    ).toBeVisible();
  },
};
