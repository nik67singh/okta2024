import { http, HttpResponse } from "msw";
import {
  categories,
  collisions,
  expertAgent,
  expertAgents,
  tools,
  questions,
} from "../tests/fixtures/studio-features";
import { dataset } from "./fixtures";

export const featureHandlers = {
  collections: [
    http.get("/api/studio/collections", () =>
      HttpResponse.json([
        {
          id: "collection-1",
          name: "Employee support knowledge",
          description: "Support policies",
          status: "active",
          details: [],
        },
      ]),
    ),
    http.get("/api/studio/rag/collections", () => HttpResponse.json([])),
    http.get("/api/studio/rag/data-sources", () => HttpResponse.json([])),
    http.get("/api/studio/rag/connectors", () =>
      HttpResponse.json([
        {
          id: "connector-storybook-web",
          source_type: "storybook-web",
          name: "Storybook Web",
          status: "active",
          pii_default_policy: "redact",
          version: 1,
          ui_config: {
            icon: "globe",
            fields: [
              {
                key: "baseUrl",
                label: "Base URL",
                type: "text",
                required: true,
                placeholder: "https://docs.example.com",
              },
            ],
          },
        },
      ]),
    ),
  ],
  users: [
    http.get("/api/studio/users/search", () =>
      HttpResponse.json({
        users: [
          {
            id: "owner-1",
            fullName: "Synthetic Owner",
            email: "storybook.synthetic@okta.com",
          },
        ],
      }),
    ),
  ],
  generation: [
    http.post("/api/fastapi/expert-agents/compare", () =>
      HttpResponse.json({ results: [] }),
    ),
    http.get("/api/fastapi/expert-agents", () =>
      HttpResponse.json(expertAgents),
    ),
    http.post("/api/fastapi/expert-agents/generate", () =>
      HttpResponse.json({
        skills: [
          {
            skill_name: "Generated support agent",
            skill_description: "Help employees",
            category_name: "Support",
            sample_utterances: ["Help with support"],
            tools_needed: [],
            guardrails: [],
            escalation_triggers: [],
            status: "new",
          },
        ],
        tools: [],
      }),
    ),
  ],
  tools: [http.get("/api/studio/tools", () => HttpResponse.json(tools))],
  health: [
    http.get("/api/studio/tools/healthcheck", () =>
      HttpResponse.json({ healthy: true, status: "healthy" }),
    ),
  ],
  agentLookups: [
    http.get("/api/studio/skills/categories", () =>
      HttpResponse.json(categories),
    ),
    http.head(
      "/api/studio/skills/name-exists",
      () => new HttpResponse(null, { status: 404 }),
    ),
    http.get("/api/studio/skills/:id/prompt", () =>
      HttpResponse.json({ prompt: "Help employees with support requests." }),
    ),
  ],
  agentDetails: [
    http.get(`/api/studio/skills/${expertAgent.skill_id}`, () =>
      HttpResponse.json(expertAgent),
    ),
  ],
  agentMutations: [
    http.post("/api/studio/skills/check-collisions", () =>
      HttpResponse.json(collisions),
    ),
    http.post("/api/studio/skills", async ({ request }) =>
      HttpResponse.json({
        ...expertAgent,
        ...((await request.json()) as object),
      }),
    ),
    http.put("/api/studio/skills/:id", async ({ request }) =>
      HttpResponse.json({
        ...expertAgent,
        ...((await request.json()) as object),
      }),
    ),
  ],
  experiments: [
    http.get("/api/studio/eval/datasets/:id/experiments", () =>
      HttpResponse.json(dataset.experiments),
    ),
  ],
  questions: [
    http.get("/api/studio/eval/datasets/:id/questions", () =>
      HttpResponse.json(questions),
    ),
  ],
};
export const expertAgentHandlers = {
  agents: [
    http.get("/api/studio/skills", () => HttpResponse.json(expertAgents)),
  ],
};
