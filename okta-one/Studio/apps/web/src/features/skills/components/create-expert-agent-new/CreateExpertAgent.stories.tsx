import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within, waitFor, fn } from "storybook/test";
import { http, HttpResponse, delay } from "msw";
import { CreateExpertAgentNew } from ".";
import {
  expertAgent,
  generatedAgent,
} from "../../../../../tests/fixtures/studio-features";
import { createExpertAgentNewTranslations as t } from "./translations";

const submitted = fn();
const createHandler = http.post("/api/studio/skills", async ({ request }) => {
  const payload = await request.json();
  submitted(payload);
  return HttpResponse.json({ ...expertAgent, ...(payload as object) });
});
const meta = {
  title: "Studio/Coworker Skills/Create",
  component: CreateExpertAgentNew,
  parameters: {
    a11y: { test: "error" },
    nextjs: { navigation: { pathname: "/coworker-skills/create-new" } },
  },
} satisfies Meta<typeof CreateExpertAgentNew>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Profile: Story = {};
export const RequiredValidation: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      await canvas.findByRole("button", { name: /^Next$/i }),
    );
    await expect(canvas.getAllByText(/required/i).length).toBeGreaterThan(0);
  },
};
export const CategoryLoading: Story = {
  parameters: {
    msw: {
      handlers: {
        agentLookups: [
          http.get("/api/studio/skills/categories", async () => {
            await delay("infinite");
            return HttpResponse.json([]);
          }),
        ],
      },
    },
  },
};
export const CategoryError: Story = {
  parameters: {
    msw: {
      handlers: {
        agentLookups: [
          http.get("/api/studio/skills/categories", () =>
            HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
          ),
        ],
      },
    },
  },
};

const prepareGeneratedAgent = () => {
  submitted.mockClear();
  sessionStorage.setItem("oap:skill-prefill", JSON.stringify(generatedAgent));
  return () => sessionStorage.removeItem("oap:skill-prefill");
};

async function completeForm(canvasElement: HTMLElement) {
  const canvas = within(canvasElement);
  await userEvent.type(
    await canvas.findByRole("textbox", { name: t.fields.systemInstruction() }),
    "Help employees with support requests.",
  );
  await userEvent.click(canvas.getByRole("button", { name: /^Next$/ }));
  await canvas.findByRole("searchbox", { name: /Search utterances/ });
  await userEvent.click(canvas.getByRole("button", { name: /^Next$/ }));
  const toolRow = await canvas.findByRole("row", {
    name: /lookup_ticket Support server 01/,
  });
  await userEvent.click(within(toolRow).getByRole("checkbox"));
  await userEvent.click(canvas.getByRole("button", { name: /^Next$/ }));
  const collectionRow = await canvas.findByRole("row", {
    name: /Employee support knowledge/,
  });
  await userEvent.click(within(collectionRow).getByRole("radio"));
  await userEvent.click(canvas.getByRole("button", { name: /^Next$/ }));
  await canvas.findByRole("heading", { name: t.ownership.title() });
  await userEvent.click(
    canvas.getByRole("button", { name: t.completion.save() }),
  );
}

export const Submission: Story = {
  beforeEach: prepareGeneratedAgent,
  parameters: { msw: { handlers: { agentMutations: [createHandler] } } },
  play: async ({ canvasElement }) => {
    await completeForm(canvasElement);
    const page = within(canvasElement.ownerDocument.body);
    await expect(
      await page.findByRole("dialog", { name: t.completion.title() }),
    ).toBeVisible();
    await expect(submitted).toHaveBeenCalledWith(
      expect.objectContaining({
        skill_name: generatedAgent.skill_name,
        utterances: generatedAgent.sample_utterances,
        tool_ids: ["tool-1"],
        collection_id: "collection-1",
      }),
    );
  },
};
export const SubmissionRecovery: Story = {
  beforeEach: prepareGeneratedAgent,
  parameters: {
    msw: {
      handlers: {
        agentMutations: [
          http.post(
            "/api/studio/skills",
            () =>
              HttpResponse.json(
                { detail: "Synthetic save failure" },
                { status: 500 },
              ),
            { once: true },
          ),
          createHandler,
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    await completeForm(canvasElement);
    const page = within(canvasElement.ownerDocument.body);
    await expect(await page.findByText(/Synthetic save failure/)).toBeVisible();
    await userEvent.click(page.getByRole("button", { name: /^Retry$/ }));
    await waitFor(() => expect(submitted).toHaveBeenCalledTimes(1));
    await expect(
      await page.findByRole("dialog", { name: t.completion.title() }),
    ).toBeVisible();
  },
};
