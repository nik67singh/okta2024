import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import {
  detailsAsText,
  drawerTitle,
  evaluationSummary,
  checklistRows,
  hitlMetadata,
  isHitlRun,
  previewOf,
  hitlContextHeader,
  retrievedCitations,
  retrievedDocuments,
  retrievedSummary,
  routingDiagnostics,
  standardMetadata,
} from "./question-detail-model";

const row = (overrides: Partial<ExperimentResultRow> = {}) =>
  ({
    question: "Does Okta require vendors to report on carbon?",
    expected_skill: "ssp-procurement-assistant",
    routed_skill: "ssp-procurement-assistant",
    match: true,
    agent_answer: "Okta requires compliance with environmental laws.",
    reference_answer: "I do not have documented guidance.",
    correctness_score: 1,
    hallucination_score: 1,
    correctness_reason: "Matches the reference.",
    hallucination_reason: "All claims supported.",
    ...overrides,
  }) as ExperimentResultRow;

const docs = [
  {
    title: "Policy A",
    uri: "https://example.test/a",
    excerpt: "First excerpt",
  },
  {
    title: "Policy A",
    uri: "https://example.test/a",
    excerpt: "Second excerpt",
  },
  { title: "Policy B", uri: "https://example.test/b", excerpt: "" },
  { title: "", uri: "https://example.test/c" },
  null,
  "not an object",
];

describe("retrievedDocuments", () => {
  it("groups the excerpts of one document under it and drops entries that are not documents", () => {
    const result = retrievedDocuments(
      row({ kendra_context: { source_docs: docs } }),
    );

    expect(result.map((doc) => doc.title)).toEqual([
      "Policy A",
      "Policy B",
      "https://example.test/c",
    ]);
    expect(result[0].excerpt).toBe("First excerpt\n\nSecond excerpt");
  });

  it("is empty when nothing was retrieved", () => {
    expect(retrievedDocuments(row())).toEqual([]);
    expect(
      retrievedDocuments(row({ kendra_context: { source_docs: [] } })),
    ).toEqual([]);
  });
});

describe("retrievedSummary", () => {
  it("counts documents, not excerpts", () => {
    expect(
      retrievedSummary(row({ kendra_context: { source_docs: docs } })),
    ).toBe("3 documents");
  });

  it("says one document in the singular", () => {
    expect(
      retrievedSummary(
        row({
          kendra_context: {
            source_docs: [{ title: "Only", uri: "https://example.test/o" }],
          },
        }),
      ),
    ).toBe("1 document");
  });

  it("says nothing was retrieved when there are no documents", () => {
    expect(retrievedSummary(row())).toBe("Nothing retrieved");
  });
});

describe("hitlContextHeader", () => {
  it("counts the source references when excerpts were kept", () => {
    expect(
      hitlContextHeader(row({ kendra_context: { source_docs: docs } })),
    ).toBe("Retrieved context · 3 source references");
  });

  it("says only the links were kept when there are no excerpts", () => {
    expect(
      hitlContextHeader(
        row({
          kendra_context: {
            source_docs: [{ title: "A", uri: "https://example.test/a" }],
          },
        }),
      ),
    ).toBe("Retrieved context · Source links only");
  });

  it("is the plain heading when nothing was retrieved", () => {
    expect(hitlContextHeader(row())).toBe("Retrieved Context");
  });
});

describe("retrievedCitations", () => {
  it("keeps a title and address, falls back to the address, and drops empty entries", () => {
    expect(
      retrievedCitations(
        row({
          citations: [
            { title: "Guide", uri: "https://example.test/g" },
            { title: "", uri: "https://example.test/h" },
            { title: " ", uri: " " },
          ],
        }),
      ),
    ).toEqual([
      { title: "Guide", uri: "https://example.test/g" },
      { title: "https://example.test/h", uri: "https://example.test/h" },
    ]);
  });

  it("is empty when the agent attached none", () => {
    expect(retrievedCitations(row())).toEqual([]);
  });
});

describe("evaluationSummary", () => {
  it("states a pass", () => {
    expect(evaluationSummary(row())).toMatch(
      /met the correctness and hallucination targets/,
    );
  });

  it("names why a question failed", () => {
    expect(evaluationSummary(row({ match: false }))).toBe(
      "This question did not pass: misrouted.",
    );
  });

  it("says when there is no complete score", () => {
    expect(
      evaluationSummary(
        row({ correctness_score: null, hallucination_score: null }),
      ),
    ).toBe("This question has no complete score yet.");
  });

  it("describes the gate for a HITL run", () => {
    expect(
      evaluationSummary(
        row({
          hitl_interrupted: true,
          hitl_turn: 1,
          turn2_hitl_type: "tool_approval",
        }),
        "hitl_2turn",
      ),
    ).toBe(
      "An approval gate fired on turn 1. The evaluation does not submit the action.",
    );
  });
});

describe("metadata", () => {
  it("shows which coworker skill the question was written for", () => {
    expect(standardMetadata(row())).toEqual([
      {
        label: "Eval ID/Title",
        value: "Coworker skill · ssp-procurement-assistant",
      },
    ]);
  });

  it("shows a dash when the question names no coworker skill", () => {
    expect(standardMetadata(row({ expected_skill: null }))[0].value).toBe("-");
  });

  it("describes the gate for a HITL run", () => {
    expect(
      hitlMetadata(
        row({
          hitl_interrupted: true,
          hitl_turn: 2,
          turn2_hitl_type: "ask_user",
        }),
      ),
    ).toEqual([
      { label: "HITL outcome", value: "Passed · Gate reached" },
      { label: "Gate turn", value: "Turn 2" },
      { label: "Gate type", value: "Question to the user" },
    ]);
  });
});

describe("isHitlRun", () => {
  it("is true only for a run evaluated as hitl_2turn", () => {
    expect(isHitlRun("hitl_2turn")).toBe(true);
    expect(isHitlRun("routing_quality")).toBe(false);
    expect(isHitlRun("full_quality")).toBe(false);
    expect(isHitlRun(null)).toBe(false);
    expect(isHitlRun(undefined)).toBe(false);
  });
});

describe("drawerTitle", () => {
  it("numbers the question from one and carries its text", () => {
    expect(drawerTitle(0, row({ question: "Vendor sustainability" }))).toBe(
      "Question #1 · Vendor sustainability",
    );
  });

  it("falls back to the number alone when the question is blank", () => {
    expect(drawerTitle(2, row({ question: "  " }))).toBe("Question #3");
  });
});

describe("previewOf", () => {
  it("leaves a short answer whole", () => {
    expect(previewOf("Short answer")).toEqual({
      text: "Short answer",
      isCut: false,
    });
  });

  it("cuts a long answer and marks it", () => {
    const result = previewOf("word ".repeat(100), 20);

    expect(result.isCut).toBe(true);
    expect(result.text.length).toBeLessThanOrEqual(21);
    expect(result.text.endsWith("…")).toBe(true);
  });
});

describe("detailsAsText", () => {
  it("includes the question, both answers, the reasons, the thread and the documents", () => {
    const text = detailsAsText(
      0,
      row({
        thread_id: "thread-1",
        kendra_context: { source_docs: docs },
      }),
      "routing-eval-1",
    );

    expect(text).toContain(
      "Question #1 · Does Okta require vendors to report on carbon?",
    );
    expect(text).toContain("Thread ID: thread-1");
    expect(text).toContain("Experiment: routing-eval-1");
    expect(text).toContain("Coworker skill answer: Okta requires compliance");
    expect(text).toContain(
      "Reference answer: I do not have documented guidance.",
    );
    expect(text).toContain("Correctness reason: Matches the reference.");
    expect(text).toContain("- Policy A (https://example.test/a)");
    expect(text).toContain("First excerpt");
  });

  it("says Not recorded for what is missing instead of printing blanks", () => {
    const text = detailsAsText(
      0,
      row({ agent_answer: "", correctness_reason: null }),
    );

    expect(text).toContain("Coworker skill answer: Not recorded");
    expect(text).toContain("Correctness reason: Not recorded");
  });
});

describe("routingDiagnostics", () => {
  it("lists the match, the error, both skills and each turn's routing", () => {
    expect(
      routingDiagnostics(
        row({
          match: true,
          routed_skills: ["People Team"],
          turn1_routed_skills: ["People Team"],
          turn2_routed_skills: [],
        }),
      ),
    ).toEqual([
      { label: "Routing match", value: "Match" },
      { label: "Error", value: "Not recorded" },
      { label: "Expected coworker skill", value: "ssp-procurement-assistant" },
      { label: "Actual coworker skill", value: "People Team" },
      { label: "Turn 1 routed", value: "People Team" },
      { label: "Turn 2 routed", value: "Not recorded" },
    ]);
  });

  it("reports a mismatch and an error", () => {
    const facts = routingDiagnostics(row({ match: false, error: "Timed out" }));

    expect(facts[0].value).toBe("Mismatch");
    expect(facts[1].value).toBe("Timed out");
  });
});

describe("checklistRows", () => {
  const checklist = [
    { label: "States the goal", status: "info" },
    {
      label: "Escalation path matches",
      status: "pass",
      note: "Both route to the People team.",
    },
    { label: "Offers a case", status: "fail" },
  ];

  it("turns each item into a row with the word that goes beside its icon", () => {
    expect(
      checklistRows(row({ correctness_checklist: checklist }), "correctness"),
    ).toEqual([
      {
        label: "States the goal",
        status: "info",
        statusText: "Note",
        note: "",
      },
      {
        label: "Escalation path matches",
        status: "pass",
        statusText: "Met",
        note: "Both route to the People team.",
      },
      {
        label: "Offers a case",
        status: "fail",
        statusText: "Not met",
        note: "",
      },
    ]);
  });

  it("words the hallucination items as supported or not supported claims", () => {
    const rows = checklistRows(
      row({
        hallucination_checklist: [
          { label: "Claim A", status: "pass" },
          { label: "Claim B", status: "fail" },
        ],
      }),
      "hallucination",
    );

    expect(rows?.map((item) => item.statusText)).toEqual([
      "Supported",
      "Not supported",
    ]);
  });

  it("reads a status this client does not know as a neutral note instead of dropping the item", () => {
    const rows = checklistRows(
      row({ correctness_checklist: [{ label: "Odd", status: "partial" }] }),
      "correctness",
    );

    expect(rows).toEqual([
      { label: "Odd", status: "info", statusText: "Note", note: "" },
    ]);
  });

  it("uses each judge's own checklist", () => {
    const r = row({
      correctness_checklist: [{ label: "C", status: "pass" }],
      hallucination_checklist: [{ label: "H", status: "fail" }],
    });

    expect(checklistRows(r, "correctness")?.[0].label).toBe("C");
    expect(checklistRows(r, "hallucination")?.[0].label).toBe("H");
  });

  it("is null when there is no checklist, so the plain text is shown", () => {
    expect(checklistRows(row(), "correctness")).toBeNull();
    expect(
      checklistRows(row({ correctness_checklist: [] }), "correctness"),
    ).toBeNull();
    expect(
      checklistRows(
        row({ correctness_checklist: [{ label: "  ", status: "pass" }] }),
        "correctness",
      ),
    ).toBeNull();
  });
});

describe("detailsAsText with checklists", () => {
  it("lists the checklist items under each reason, after the evaluator's own text", () => {
    const text = detailsAsText(
      0,
      row({
        correctness_checklist: [
          { label: "Path matches", status: "pass", note: "Same team." },
          { label: "Offers a case", status: "fail" },
        ],
        hallucination_checklist: [{ label: "Claim A", status: "fail" }],
      }),
    );

    expect(text).toContain("Correctness reason: Matches the reference.");
    expect(text).toContain("  - Met: Path matches (Same team.)");
    expect(text).toContain("  - Not met: Offers a case");
    expect(text).toContain("  - Not supported: Claim A");
  });

  it("is unchanged for a run without checklists", () => {
    const text = detailsAsText(0, row());

    expect(text).toContain("Correctness reason: Matches the reference.");
    expect(text).not.toContain("  - ");
  });
});

describe("an ordinary run whose dataset carries a follow-up message", () => {
  // The backend copies a dataset's followup_message onto every row, but only a 2-turn run ever
  // sends it. The layout follows the run's eval type, not that text.
  const ordinary = row({
    followup_message: "Go ahead",
    turn2_hitl_type: "tool_approval",
    hitl_interrupted: true,
    hitl_turn: 1,
  });

  it("keeps the ordinary summary and does not describe a gate that never ran", () => {
    expect(evaluationSummary(ordinary, "routing_quality")).toMatch(
      /met the correctness and hallucination targets/,
    );
  });

  it("copies the reference answer, score reasons and thread id, not an unsent follow-up", () => {
    const text = detailsAsText(
      0,
      { ...ordinary, thread_id: "thread-9" },
      "exp",
      "routing_quality",
    );

    expect(text).toContain("Thread ID: thread-9");
    expect(text).toContain(
      "Reference answer: I do not have documented guidance.",
    );
    expect(text).toContain("Correctness reason: Matches the reference.");
    expect(text).not.toContain("Turn 2 · User follow-up");
  });
});

describe("detailsAsText for a 2-turn run", () => {
  const hitl = row({
    hitl_interrupted: true,
    hitl_turn: 1,
    turn2_hitl_type: "tool_approval",
    followup_message: "Go ahead",
    hitl_response: "Approve the referral payment?",
    match: true,
    routed_skills: ["People Team"],
    citations: [{ title: "Referral guide", uri: "https://example.test/g" }],
    kendra_context: { source_docs: docs },
  });

  it("exports what the drawer shows: the approval prompt, routing diagnostics and citations", () => {
    const text = detailsAsText(0, hitl, "exp", "hitl_2turn");

    expect(text).toContain(
      "Recorded approval prompt: Approve the referral payment?",
    );
    expect(text).toContain("Routing and diagnostics:");
    expect(text).toContain("  Routing match: Match");
    expect(text).toContain("  Actual coworker skill: People Team");
    expect(text).toContain("Citations:");
    expect(text).toContain("  - Referral guide (https://example.test/g)");
    expect(text).toContain("[1] Policy A (https://example.test/a)");
    expect(text).toContain("Turn 2 · User follow-up: Go ahead");
  });

  it("leaves out the score reasons the drawer hides for a 2-turn run", () => {
    const text = detailsAsText(0, hitl, "exp", "hitl_2turn");

    expect(text).not.toContain("Correctness reason");
    expect(text).not.toContain("Hallucination reason");
  });
});

describe("detailsAsText for a failed question", () => {
  it("keeps the error message", () => {
    const text = detailsAsText(
      0,
      row({ error: "Request timed out after 120s" }),
      "exp",
      "routing_quality",
    );

    expect(text).toContain("Error: Request timed out after 120s");
  });
});
