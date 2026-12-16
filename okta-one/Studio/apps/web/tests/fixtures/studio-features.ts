import type { SkillResponse, ToolListResponse } from "@/lib/apiClient";
import { agents, dataset } from "../../.storybook/fixtures";

export const expertAgent: SkillResponse = {
  ...agents[0],
  status: "draft",
  created_by: "builder@example.test",
  category_id: "00000000-0000-4000-8000-000000000200",
  category_name: "Support",
  category_display_name: "Kota",
  utterances: Array.from({ length: 12 }, (_, index) => ({
    utterance_id: `utterance-${index}`,
    utterance_text: `Help with employee support request ${index + 1}`,
    created_by: "builder@example.test",
  })),
};
export const expertAgents = [
  expertAgent,
  ...agents.slice(1).map((agent) => ({
    ...agent,
    category_display_name: "Kota",
    created_by: "builder@example.test",
  })),
];
export const generatedAgent = {
  skill_name: "Generated support agent",
  skill_description: "Help employees with support requests",
  category_name: "Support",
  sample_utterances: expertAgent.utterances!.map((item) => item.utterance_text),
};
export const datasets = Array.from({ length: 12 }, (_, index) => ({
  ...dataset,
  id:
    index === 0
      ? dataset.id
      : `00000000-0000-4000-8000-${String(101 + index).padStart(12, "0")}`,
  name: index === 0 ? dataset.name : `Support dataset ${index + 1}`,
  created_at: "2026-09-01T12:00:00Z",
  created_by: "builder@example.test",
}));
export const tools: ToolListResponse[] = Array.from(
  { length: 12 },
  (_, index) => ({
    id: `tool-${index + 1}`,
    name: `Support server ${String(index + 1).padStart(2, "0")}`,
    mcpServerName: `Support server ${String(index + 1).padStart(2, "0")}`,
    mcpUrl: `https://tools.example.test/${index + 1}/mcp`,
    status: index === 1 ? "disabled" : "active",
    authMethod: "none",
    lastModifiedUser: "builder@example.test",
    lastModifiedDate: "2026-09-01T12:00:00Z",
    toolNames: ["lookup_ticket", "create_ticket"],
    toolCount: 2,
  }),
);
export const questions = Array.from({ length: 12 }, (_, index) => ({
  id: `question-${index + 1}`,
  inputs: { input: `How do I resolve support request ${index + 1}?` },
  outputs: {
    expected_output: "Open a support ticket.",
    expected_skill: expertAgent.skill_name,
  },
}));
export const categories = [
  {
    category_id: expertAgent.category_id,
    category_name: "Support",
    display_name: "Kota",
  },
];
export const collisions = {
  description_checked: true,
  utterances_checked: true,
  description_collisions: [],
  utterance_collisions: [
    {
      utterance_id: expertAgent.utterances![0].utterance_id,
      utterance_text: expertAgent.utterances![0].utterance_text,
      matched_skill_id: agents[1].skill_id,
      matched_skill_name: agents[1].skill_name,
      matched_utterance_id: "matched-utterance",
      matched_utterance_text: "Help with employee support",
      similarity: 0.91,
      owners: [{ name: "Story Builder", email: "builder@example.test" }],
    },
  ],
};

export const digitalCoworkers = [
  {
    categoryName: "Dex",
    displayName: "Dex",
    subtitle: "Orchestrator for digital coworkers",
    status: "active",
    capabilities: [
      "Understands intent",
      "Selects best coworker(s)",
      "Shares context",
      "Orchestrates and tracks outcomes",
      "Handles permissions and guardrails",
    ],
  },
  {
    categoryName: "People",
    displayName: "Poppy",
    subtitle: "Department: People Ops",
    status: "active",
    capabilities: [
      "Answer HR questions",
      "Update profile and benefits",
      "Create or track HR tickets",
      "Guide policies and processes",
    ],
  },
  {
    categoryName: "IT Support",
    displayName: "Kota",
    subtitle: "Department: IT Support",
    status: "active",
    capabilities: [
      "Troubleshoot issues",
      "Reset access and devices",
      "Create and track IT tickets",
      "Guide software and security help",
    ],
  },
  {
    categoryName: "Finance",
    displayName: "Journey",
    subtitle: "Department: Travel & Expenses",
    status: "active",
    capabilities: [
      "Book travel",
      "Manage expenses",
      "Check policies",
      "Create and track expense reports",
      "Suggest options and approvals",
    ],
  },
  {
    categoryName: "Legal",
    displayName: "Amicus",
    subtitle: "Department: Legal Support",
    status: "pending",
    capabilities: [
      "Answers policy, process, and compliance questions",
      "Drafts and reviews documents",
      "Creates and tracks legal requests",
      "Guides approvals and next steps",
    ],
  },
  {
    categoryName: "Procurement",
    displayName: "Procurement",
    subtitle: "Department: Procurement Support",
    status: "pending",
    capabilities: [
      "Finds and compares suppliers",
      "Creates and tracks purchase requests",
      "Answers policy and approval questions",
      "Answers vendor and contract questions",
    ],
  },
].map(
  ({ categoryName, displayName, subtitle, capabilities, status }, index) => ({
    capabilities,
    category_name: categoryName,
    created_at: "2026-10-19T00:00:00Z",
    display_name: displayName,
    display_order: index,
    has_logo: true,
    id: `coworker-${index + 1}`,
    skill_count: 5 - index,
    slug: String(displayName).toLowerCase(),
    status: status ?? "active",
    subtitle,
    updated_at: "2026-10-19T00:00:00Z",
  }),
);
