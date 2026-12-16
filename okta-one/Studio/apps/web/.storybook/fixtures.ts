import type {
  EvalDataset,
  ExperimentResultRow,
} from "../src/lib/studioApi/eval-datasets";
import type { SkillResponse } from "../src/lib/apiClient";
import { STUDIO_POLICY_KEYS } from "../src/lib/capabilities";

export const policies = Object.fromEntries(
  STUDIO_POLICY_KEYS.map((key) => [
    key,
    { allowed: true, filterByOwner: false, skillNames: [] },
  ]),
);

export const session = {
  accessToken: "",
  idToken: "",
  user: {
    id: "storybook-builder",
    name: "Story Builder",
    email: "builder@example.test",
  },
  expires: "2099-01-01T00:00:00Z",
  groups: ["udp-rag-test-users", "udp-rag-test-admins"],
};
export const agents: SkillResponse[] = Array.from(
  { length: 12 },
  (_, index) => ({
    skill_id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, "0")}`,
    skill_name: `Support agent ${String(index + 1).padStart(2, "0")}`,
    skill_description: "Employee support",
    status: "active",
    category_name: "Support",
    updated_at: "2026-09-01T12:00:00Z",
    created_at: "2026-09-01T12:00:00Z",
    tools: [],
    utterances: [],
  }),
);
export const dataset: EvalDataset = {
  id: "00000000-0000-4000-8000-000000000100",
  name: "Support golden dataset",
  description: "Employee support questions",
  example_count: 100,
  experiment_count: 8,
  experiments: [
    {
      id: "session-1",
      eval_id: "run-1",
      name: "Support routing evaluation",
      status: "completed",
      created_at: "2026-09-01T12:00:00Z",
      eval_type: "routing_quality",
      skill_ids: [agents[0].skill_id],
      skill_names: [agents[0].skill_name],
      metrics: { routing_accuracy: 0.92, correctness: 0.95, hallucination: 1 },
    },
  ],
};
export const questionRows: ExperimentResultRow[] = [
  {
    question: "How can I reset my password?",
    expected_skill: agents[0].skill_name,
    routed_skill: agents[0].skill_name,
    match: true,
    agent_answer: "Open account settings and choose Reset password.",
    reference_answer: "Reset the password in account settings.",
    correctness_score: 0.95,
    hallucination_score: 1,
    correctness_reason: "The response matches the reference answer.",
    hallucination_reason: "All claims are supported.",
    unsupported_claim_count: 0,
  },
];
