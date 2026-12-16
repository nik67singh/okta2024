import {
  questionFields,
  questionsCsv,
  formatDate,
  formatScore,
  datasetActiveEvalId,
} from "./detail-utils";
import {
  parseDatasetQuestions,
  parseExperimentMetrics,
  parseEvalRunStatus,
  parseEvalCancellation,
} from "@/lib/studioApi/eval-datasets";

it("reads uploaded messages and respects legacy alias precedence", () => {
  expect(
    questionFields({
      id: "q",
      inputs: { messages: [{ content: "Question" }], input: "ignored" },
      outputs: {
        expected_answer: "Answer",
        expected_output: "ignored",
        expected_skill: "fallback",
      },
      metadata: { expected_skill: "HR" },
    }),
  ).toEqual({
    input: "Question",
    expectedOutput: "Answer",
    expectedSkill: "HR",
  });
  expect(
    questionFields({
      id: "q",
      inputs: { question: "Old question" },
      outputs: { output: "Old answer", expected_skill: "HR" },
    }),
  ).toEqual({
    input: "Old question",
    expectedOutput: "Old answer",
    expectedSkill: "HR",
  });
  expect(
    questionFields({ id: "q", inputs: { messages: [null], input: 123 } }),
  ).toEqual({ input: "", expectedOutput: "", expectedSkill: "" });
});
it("escapes commas, quotes, newlines and spreadsheet formulas", () => {
  expect(
    questionsCsv([
      {
        id: "q",
        inputs: { input: 'a,"b"\nc' },
        outputs: { output: "=SUM(A1)" },
      },
    ]),
  ).toBe(
    'input,expected_output,expected_skill\r\n"a,""b""\nc","\'=SUM(A1)",""',
  );
});
it("preserves zero scores, inverts faithfulness once and avoids invented dates", () => {
  expect(formatScore(0)).toBe("0%");
  expect(formatScore(0.9, true)).toBe("10%");
  expect(formatScore(null)).toBe("-");
  expect(formatDate("invalid")).toBe("-");
});
it("validates untyped API data at the adapter boundary", () => {
  expect(parseDatasetQuestions([{ id: "q", inputs: null }])).toHaveLength(1);
  expect(() => parseDatasetQuestions([{ id: "q", inputs: "bad" }])).toThrow();
  expect(() =>
    parseExperimentMetrics({ metrics: { correctness: 2 } }),
  ).toThrow();
  expect(
    parseExperimentMetrics({ metrics: { correctness: 0, hallucination: null } })
      .metrics.correctness,
  ).toBe(0);
  expect(
    parseEvalRunStatus({
      eval_id: "job",
      status: "running",
      total: 2,
      completed: 1,
    }).permissions,
  ).toBeUndefined();
  expect(() =>
    parseEvalRunStatus({
      eval_id: "job",
      status: "running",
      total: 2,
      completed: 1,
      permissions: { canCancel: "true" },
    }),
  ).toThrow();
  expect(parseEvalCancellation({ status: "completed" }).status).toBe(
    "completed",
  );
});

describe("datasetActiveEvalId", () => {
  const running = { eval_id: "e-bob", status: "running" };
  it("uses the previews when the server lists no active_runs (in-process runner)", () => {
    expect(datasetActiveEvalId({ id: "d", experiments: [running] })).toBe(
      "e-bob",
    );
  });
  it("ignores another person's run when the server lists active_runs", () => {
    expect(
      datasetActiveEvalId({
        id: "d",
        active_run: null,
        active_runs: [{ eval_id: "e-bob", created_by: "bob@okta.com" }],
        experiments: [running],
      }),
    ).toBeUndefined();
  });
  it("returns the caller's own run when the server lists active_runs", () => {
    expect(
      datasetActiveEvalId({
        id: "d",
        active_run: { eval_id: "e-alice" },
        active_runs: [{ eval_id: "e-bob" }, { eval_id: "e-alice" }],
        experiments: [running],
      }),
    ).toBe("e-alice");
  });
});
