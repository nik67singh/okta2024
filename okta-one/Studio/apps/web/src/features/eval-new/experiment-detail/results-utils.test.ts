import {
  agentPerformance,
  average,
  failures,
  hallucinationRate,
  resultsCsv,
} from "./results-utils";
import {
  parseExperimentDetails,
  parseExperimentMetrics,
} from "@/lib/studioApi/eval-datasets";

it("does not turn missing scores into zero; inverts faithfulness once", () => {
  expect(average([null, undefined])).toBeUndefined();
  expect(average([0, 1, null])).toBe(0.5);
  expect(hallucinationRate(0.8)).toBeCloseTo(0.2);
  expect(hallucinationRate(null)).toBeUndefined();
});
it("groups by expected agent and retains untested routing pool agents", () => {
  const agents = agentPerformance(
    [
      {
        question: "a",
        expected_skill: "Support",
        match: true,
        correctness_score: 0,
      },
    ],
    ["Support", "HR"],
  );
  expect(agents[0]).toMatchObject({ questions: 1, routing: 1, correctness: 0 });
  expect(agents[1]).toMatchObject({ questions: 0, routing: undefined });
});
it("uses explicit failure signals and keeps execution errors separate", () => {
  expect(failures({ question: "a" })).toEqual([]);
  expect(
    failures({ question: "a", match: false, is_retrieval_gap: true }),
  ).toEqual(["routing", "retrieval"]);
  expect(failures({ question: "a", error: "failed", match: false })).toEqual([
    "execution",
  ]);
});
it("validates API responses and accepts legacy missing fields", () => {
  expect(
    parseExperimentDetails({
      session_id: "s",
      total_runs: 1,
      runs: [{ question: "a" }],
    }).runs,
  ).toHaveLength(1);
  expect(() =>
    parseExperimentDetails({
      session_id: "s",
      total_runs: 1,
      runs: [{ question: "a", hallucination_score: 20 }],
    }),
  ).toThrow();
  expect(parseExperimentMetrics({ metrics: {} }).total_runs).toBeUndefined();
});
it("escapes CSV and neutralizes spreadsheet formula cells", () => {
  const csv = resultsCsv([
    {
      question: '=HYPERLINK("url")',
      agent_answer: "line1\nline2",
      hallucination_score: 1,
    },
  ]);
  expect(csv).toContain('"\'=HYPERLINK(""url"")"');
  expect(csv).toContain('"line1\nline2"');
  expect(csv).not.toContain("undefined");
});

// BTGAI-3802: the HITL pause prompt reaches the table and the export.
it("keeps the pause prompt the backend sends instead of dropping it", () => {
  const details = parseExperimentDetails({
    session_id: "s",
    total_runs: 2,
    runs: [
      {
        question: "paused",
        hitl_interrupted: true,
        hitl_response: "Which environment do you mean?",
      },
      { question: "done", hitl_interrupted: false, hitl_response: "" },
    ],
  });

  expect(details.runs[0].hitl_response).toBe("Which environment do you mean?");
  expect(details.runs[1].hitl_response).toBe("");
});

it("still parses a run from before the prompt was recorded", () => {
  const details = parseExperimentDetails({
    session_id: "s",
    total_runs: 1,
    runs: [{ question: "old", hitl_interrupted: true }],
  });

  expect(details.runs[0].hitl_response).toBeUndefined();
});

it("exports the pause prompt as the last column, blank for a run that did not pause", () => {
  const csv = resultsCsv([
    { question: "paused", hitl_response: "Which environment?" },
    { question: "done", hitl_response: "" },
  ]);
  const [header, paused, done] = csv.split("\r\n");

  expect(header.endsWith(',"hitl_prompt"')).toBe(true);
  expect(paused.endsWith(',"Which environment?"')).toBe(true);
  expect(done.endsWith(',""')).toBe(true);
});
