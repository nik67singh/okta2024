import {
  diagnosticMatch,
  diagnosticRows,
  meetsTarget,
  readiness,
  selectedQuestion,
  questionStatus,
} from "./diagnostic-model";
import { agentPerformance } from "./results-utils";

it("classifies question status using routing and quality boundaries without inventing missing scores", () => {
  const row = {
    question: "a",
    match: true,
    correctness_score: 0.8,
    hallucination_score: 1,
  };
  expect(questionStatus(row)).toBe("success");
  expect(questionStatus({ ...row, hallucination_score: 0.8 })).toBe("failed");
  expect(questionStatus({ ...row, correctness_score: 0.79 })).toBe("failed");
  expect(questionStatus({ ...row, match: false })).toBe("failed");
  expect(questionStatus({ ...row, error: "Timeout" })).toBe("failed");
  expect(questionStatus({ question: "a", match: true })).toBe("notScored");
});

it("includes unrouted and errored questions in routing accuracy", () => {
  const [agent] = agentPerformance(
    [
      { question: "a", expected_skill: "Support", match: true },
      { question: "b", expected_skill: "Support", error: "Timeout" },
    ],
    ["Support"],
  );
  expect(agent.routing).toBe(0.5);
});
it("does not label the 20% hallucination boundary as passing", () => {
  expect(meetsTarget(1 - 0.8, "hallucination")).toBe(false);
  expect(meetsTarget(0.19, "hallucination")).toBe(true);
  expect(meetsTarget(0.8, "correctness")).toBe(true);
});
it("distinguishes system errors, missing scores and scored readiness", () => {
  const base = {
    name: "Support",
    questions: 1,
    errors: 0,
    routing: 1,
    correctness: 0.9,
    hallucination: 0.1,
  };
  expect(readiness(base)).toBe("meetsTargets");
  expect(readiness({ ...base, hallucination: 0.2 })).toBe("belowTargets");
  expect(readiness({ ...base, correctness: undefined })).toBe("notScored");
  expect(readiness({ ...base, errors: 1 })).toBe("systemErrors");
});
it("preserves unavailable classifications and uses the two-claim threshold", () => {
  expect(diagnosticMatch({ question: "a" }, "wrongAnswer")).toBeUndefined();
  expect(diagnosticMatch({ question: "a" }, "noKnowledge")).toBe(true);
  expect(
    diagnosticMatch({ question: "a", unsupported_claim_count: 1 }, "claims"),
  ).toBe(false);
  expect(
    diagnosticMatch({ question: "a", unsupported_claim_count: 2 }, "claims"),
  ).toBe(true);
  expect(
    diagnosticRows([{ question: "a" }]).find((row) => row.id === "safety")
      ?.count,
  ).toBeUndefined();
});
it("filters clicked diagnostic counts and agents without changing row identity", () => {
  const row = {
    question: "a",
    expected_skill: "Support",
    match: false,
    routed_skills: [],
  };
  expect(selectedQuestion(row, { agent: "Support" })).toBe(true);
  expect(selectedQuestion(row, { failure: "noRoute" })).toBe(true);
  expect(selectedQuestion(row, { failure: "wrongRoute" })).toBe(false);
});
it("distinguishes wrongAnswer (expected skill invoked but lost) from wrongRoute (never invoked)", () => {
  const wrongAnswerRow = {
    question: "a",
    expected_skill: "Support",
    routed_skill: "Billing",
    routed_skills: ["Billing", "Support"],
    match: false,
  };
  expect(diagnosticMatch(wrongAnswerRow, "wrongAnswer")).toBe(true);
  expect(diagnosticMatch(wrongAnswerRow, "wrongRoute")).toBe(false);
  const wrongRouteRow = {
    question: "a",
    expected_skill: "Support",
    routed_skill: "Billing",
    routed_skills: ["Billing"],
    match: false,
  };
  expect(diagnosticMatch(wrongRouteRow, "wrongAnswer")).toBe(false);
  expect(diagnosticMatch(wrongRouteRow, "wrongRoute")).toBe(true);
});
it("classifies noKnowledge from empty context or a retrieval-gap reason keyword", () => {
  expect(
    diagnosticMatch(
      { question: "a", kendra_context: { context_text: "", source_docs: [] } },
      "noKnowledge",
    ),
  ).toBe(true);
  expect(
    diagnosticMatch(
      {
        question: "a",
        kendra_context: { context_text: "Some docs", source_docs: ["doc"] },
        correctness_reason: "The context does not cover this question.",
      },
      "noKnowledge",
    ),
  ).toBe(true);
  expect(
    diagnosticMatch(
      {
        question: "a",
        kendra_context: { context_text: "Some docs", source_docs: ["doc"] },
        correctness_reason: "The answer matches the reference.",
      },
      "noKnowledge",
    ),
  ).toBe(false);
});

// BTGAI-3802: adding the HITL column must not change what the "HITL interruption" card and
// filter count; they read hitl_interrupted, not the prompt text.
describe("human review interruption", () => {
  const rows = [
    {
      question: "a",
      hitl_interrupted: true,
      hitl_response: "Which environment?",
    },
    { question: "b", hitl_interrupted: true, hitl_response: "" },
    { question: "c", hitl_interrupted: false, hitl_response: "" },
    { question: "d" },
  ];

  it("counts the paused runs by the flag, whatever the prompt text", () => {
    const human = diagnosticRows(rows).find((entry) => entry.id === "human");

    expect(human?.count).toBe(2);
  });

  it("matches each row by the flag alone", () => {
    expect(rows.map((row) => diagnosticMatch(row, "human"))).toEqual([
      true,
      true,
      false,
      undefined,
    ]);
  });
});
