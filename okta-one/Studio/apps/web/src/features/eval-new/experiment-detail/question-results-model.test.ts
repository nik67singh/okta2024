import {
  emptyQuestionFilters,
  filtersForSelection,
  filterQuestions,
  sortQuestions,
  routedAgents,
  type QuestionRow,
} from "./question-results-model";
import { failures } from "./results-utils";
import { questionStatus } from "./diagnostic-model";
import { questionResultFilters } from "./question-result-filters";

it("configures the standard DataView filters with diagnostic selections", () => {
  const config = questionResultFilters([], {
    ...emptyQuestionFilters,
    expected: ["Support"],
    failure: ["system"],
  });
  expect(config.map(({ id, variant }) => ({ id, variant }))).toEqual([
    { id: "expected", variant: "multi-select" },
    { id: "routed", variant: "multi-select" },
    { id: "routing", variant: "multi-select" },
    { id: "failure", variant: "multi-select" },
  ]);
  expect(config[0]).toMatchObject({
    value: [{ value: "Support", label: "Support" }],
    options: [{ value: "Support", label: "Support" }],
  });
  expect(config[3].value).toEqual([
    { value: "system", label: expect.any(String) },
  ]);
  expect(config[3].options?.map(({ value }) => value)).toEqual(
    expect.arrayContaining(["wrongAnswer", "noKnowledge"]),
  );
});

it("offers each failure mode once, with no separate correctness and hallucination halves (BTGAI-3546)", () => {
  const failure = questionResultFilters([], emptyQuestionFilters).find(
    (filter) => filter.id === "failure",
  );
  const options = failure?.options ?? [];

  expect(options.map(({ value }) => value)).toEqual([
    "system",
    "routingGroup",
    "wrongAnswer",
    "noRoute",
    "wrongRoute",
    "qualityGroup",
    "safety",
    "human",
    "retrievalGap",
    "noKnowledge",
    "claims",
  ]);
  expect(options.map(({ label }) => label)).toEqual(
    expect.arrayContaining(["Routing accuracy", "Correctness & Hallucination"]),
  );
  for (const label of [
    "Correctness below 80%",
    "Hallucination at or above 20%",
  ])
    expect(options.map((option) => option.label)).not.toContain(label);
  expect(new Set(options.map(({ label }) => label)).size).toBe(options.length);
});

it("still shows a row's own correctness and hallucination flags", () => {
  const row = {
    question: "q",
    correctness_score: 0.5,
    hallucination_score: 0.5,
  };
  expect(failures(row)).toEqual(["lowCorrectness", "highHallucination"]);
});

it("uses the legacy actual agent when the routed array is empty", () => {
  const row = { question: "Example", routed_skills: [], routed_skill: "Sales" };
  expect(routedAgents(row)).toEqual(["Sales"]);
  const data = [{ row, index: 0 }];
  expect(
    filterQuestions(data, { ...emptyQuestionFilters, routed: ["Sales"] }),
  ).toEqual(data);
  expect(
    filterQuestions(data, { ...emptyQuestionFilters, search: "sales" }),
  ).toEqual(data);
  expect(routedAgents({ ...row, routed_skills: ["HR"] })).toEqual(["HR"]);
  expect(routedAgents({ question: "Example", routed_skills: [] })).toEqual([]);
});

const rows: QuestionRow[] = [
  {
    index: 0,
    row: {
      question: "Zulu",
      expected_skill: "Support",
      routed_skills: ["HR", "Sales"],
      match: false,
      correctness_score: 0,
      hallucination_score: 0.8,
      unsupported_claim_count: 3,
      correctness_reason: "Incorrect entitlement",
      agent_answer: "Contact HR",
    },
  },
  {
    index: 1,
    row: {
      question: "Alpha",
      expected_skill: "HR",
      routed_skill: "HR",
      match: true,
      correctness_score: 1,
      hallucination_score: 1,
      unsupported_claim_count: 0,
      hallucination_reason: "Grounded in policy",
    },
  },
  { index: 2, row: { question: "Missing", expected_skill: "Support" } },
];

it.each(["ENTITLEMENT", "contact hr", "policy"])(
  "searches question, answer and both reasoning fields: %s",
  (search) => {
    expect(
      filterQuestions(rows, { ...emptyQuestionFilters, search }),
    ).toHaveLength(1);
  },
);
it("combines independent expected, routed, routing and failure filters", () => {
  expect(
    filterQuestions(rows, {
      ...emptyQuestionFilters,
      expected: ["Support"],
      routed: ["Sales"],
      routing: ["misrouted"],
      failure: ["claims"],
    }),
  ).toEqual([rows[0]]);
  expect(
    filterQuestions(rows, {
      ...emptyQuestionFilters,
      expected: ["Support"],
      routing: ["matched"],
    }),
  ).toEqual([]);
  expect(
    filterQuestions(rows, { ...emptyQuestionFilters, routed: ["HR"] }),
  ).toEqual(rows.slice(0, 2));
});
it("selects multiple values within the same filter", () => {
  expect(
    filterQuestions(rows, {
      ...emptyQuestionFilters,
      expected: ["Support", "HR"],
    }),
  ).toEqual(rows);
});
it("uses the same filters for diagnostic selections and can clear them", () => {
  expect(
    filterQuestions(rows, filtersForSelection({ agent: "Support" })),
  ).toEqual([rows[0], rows[2]]);
  expect(
    filterQuestions(rows, filtersForSelection({ failure: "wrongRoute" })),
  ).toEqual([rows[0]]);
  expect(filterQuestions(rows, emptyQuestionFilters)).toEqual(rows);
});
it("classifies noKnowledge as a real match when no context was retrieved", () => {
  expect(
    filterQuestions(rows, {
      ...emptyQuestionFilters,
      failure: ["noKnowledge"],
    }),
  ).toEqual(rows);
});
it.each([
  ["question", false, [1, 2, 0]],
  ["question", true, [0, 2, 1]],
  ["correctness_score", false, [0, 1, 2]],
  ["correctness_score", true, [1, 0, 2]],
  ["hallucination_score", false, [1, 0, 2]],
  ["hallucination_score", true, [0, 1, 2]],
  ["unsupported_claim_count", false, [1, 0, 2]],
  ["unsupported_claim_count", true, [0, 1, 2]],
] as const)(
  "sorts %s descending=%s with missing scores last",
  (id, desc, expected) => {
    expect(
      sortQuestions(rows, [{ id, desc }]).map((entry) => entry.index),
    ).toEqual(expected);
    expect(rows.map((entry) => entry.index)).toEqual([0, 1, 2]);
  },
);
it.each([
  {
    question: "low correctness",
    match: true,
    correctness_score: 0.79,
    hallucination_score: 1,
  },
  {
    question: "high hallucination",
    match: true,
    correctness_score: 1,
    hallucination_score: 0.8,
  },
  { question: "misroute", match: false },
  { question: "system", error: "Timeout" },
])("every failure status has a specific flag: $question", (row) => {
  expect(questionStatus(row)).toBe("failed");
  expect(failures(row).length).toBeGreaterThan(0);
});
