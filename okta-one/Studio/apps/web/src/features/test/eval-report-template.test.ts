import { generateEvalHtmlReport } from "./eval-report-template";
import { isHitlOnlyReport, buildEvalResultsCsvRows } from "./use-eval-runs";
import type { EvalRunRow, EvalType } from "./eval-insights";

// BTGAI-2804 follow-up (Copilot review on PR #695): the CSV export's HITL
// column decision must not depend on fetch/response order when multiple
// experiments of different eval types are selected together.
describe("isHitlOnlyReport", () => {
  it("is true when every selected experiment is hitl_2turn", () => {
    expect(isHitlOnlyReport(["hitl_2turn", "hitl_2turn"])).toBe(true);
  });

  it("is false when any selected experiment is not hitl_2turn, regardless of order", () => {
    expect(isHitlOnlyReport(["hitl_2turn", "routing_quality"])).toBe(false);
    expect(isHitlOnlyReport(["routing_quality", "hitl_2turn"])).toBe(false);
  });

  it("is false for a routing_quality-only selection", () => {
    expect(isHitlOnlyReport(["routing_quality"])).toBe(false);
  });

  it("is false for an empty selection", () => {
    expect(isHitlOnlyReport([])).toBe(false);
  });
});

// BTGAI-3195: the "HITL" column/cell shows for every eval type. It used to be
// hitl_2turn-only (BTGAI-2804), on the theory that hitl_interrupted/
// hitl_response was just an incidental signal for routing_quality/
// full_quality. That stopped being true once the backend eval loop stopped
// auto-answering an ask_user pause on non-hitl_2turn runs (BTGAI-3195) — the
// interrupt is now left intact, so a routing_quality/full_quality row that
// hit one needs this column to explain why, instead of reading as an
// unexplained miss with a blank/odd answer.
function buildRun(
  overrides: Partial<EvalRunRow> & { eval_type: EvalType },
): EvalRunRow {
  return {
    experiment: "exp-1",
    question: "What is the PTO policy?",
    expected_skill: "hr-policy",
    routed_skill: "hr-policy",
    routed_skills: ["hr-policy"],
    turn1_routed_skills: [],
    turn2_routed_skills: [],
    followup_message: "",
    turn2_hitl_type: "",
    turn2_hitl_form: "",
    turn2_hitl_form_id: "",
    turn2_hitl_category: "",
    hitl_turn: 0,
    match: true,
    agent_answer: "PTO is 15 days.",
    reference_answer: "PTO is 15 days per year.",
    correctness_score: 0.9,
    correctness_reason: "close match",
    hallucination_score: 0.05,
    hallucination_reason: "no unsupported claims",
    unsupported_claim_count: 0,
    relevance_score: null,
    relevance_reason: "",
    specificity_score: null,
    specificity_reason: "",
    format_compliance_score: null,
    format_compliance_reason: "",
    citations: [],
    error: "",
    hitl_interrupted: false,
    hitl_response: "",
    kendra_context: null,
    ...overrides,
  };
}

describe("generateEvalHtmlReport — HITL column (BTGAI-3195)", () => {
  it("shows the HITL column/cell for routing_quality reports when a run hit an interrupt", () => {
    const runs = [
      buildRun({
        eval_type: "routing_quality",
        hitl_interrupted: true,
        hitl_response: "approve_ticket_creation?",
      }),
    ];

    const html = generateEvalHtmlReport(runs, {
      datasetName: "routing-eval",
      experimentCount: 1,
    });

    expect(html).toContain("<th>HITL</th>");
    expect(html).toContain("approve_ticket_creation?");
  });

  it("shows the HITL column/cell for full_quality reports when a run hit an interrupt", () => {
    const runs = [
      buildRun({
        eval_type: "full_quality",
        hitl_interrupted: true,
        hitl_response: "some HITL payload",
      }),
    ];

    const html = generateEvalHtmlReport(runs, {
      datasetName: "full-quality-eval",
      experimentCount: 1,
    });

    expect(html).toContain("<th>HITL</th>");
    expect(html).toContain("some HITL payload");
  });

  it("still shows the HITL column/cell for hitl_2turn reports", () => {
    const runs = [
      buildRun({
        eval_type: "hitl_2turn",
        followup_message: "please proceed",
        hitl_interrupted: true,
        hitl_response: "approve_ticket_creation?",
      }),
    ];

    const html = generateEvalHtmlReport(runs, {
      datasetName: "hitl-eval",
      experimentCount: 1,
    });

    expect(html).toContain("<th>HITL</th>");
    expect(html).toContain("approve_ticket_creation?");
  });
});

describe("generateEvalHtmlReport — Turn 1 Routed column gating (BTGAI-2804)", () => {
  it("omits the Turn 1 Routed column/cell for routing_quality reports", () => {
    const runs = [
      buildRun({
        eval_type: "routing_quality",
        routed_skills: ["hr-policy"],
        turn1_routed_skills: ["hr-policy"],
      }),
    ];

    const html = generateEvalHtmlReport(runs, {
      datasetName: "routing-eval",
      experimentCount: 1,
    });

    expect(html).not.toContain("Turn 1 Routed");
  });

  it("omits the Turn 1 Routed column/cell for full_quality reports", () => {
    const runs = [
      buildRun({
        eval_type: "full_quality",
        routed_skills: ["hr-policy"],
        turn1_routed_skills: ["hr-policy"],
      }),
    ];

    const html = generateEvalHtmlReport(runs, {
      datasetName: "full-quality-eval",
      experimentCount: 1,
    });

    expect(html).not.toContain("Turn 1 Routed");
  });

  it("still shows the Turn 1 Routed column/cell for hitl_2turn reports", () => {
    const runs = [
      buildRun({
        eval_type: "hitl_2turn",
        followup_message: "please proceed",
        turn1_routed_skills: ["hr-policy"],
      }),
    ];

    const html = generateEvalHtmlReport(runs, {
      datasetName: "hitl-eval",
      experimentCount: 1,
    });

    expect(html).toContain("Turn 1 Routed");
    expect(html).toContain("hr-policy");
  });
});

// BTGAI-2804 (found after initial fix landed): EvalResultsPanel's downloadCsv
// is a SEPARATE CSV export path from eval-results-tab.tsx's — it had the same
// unconditional Turn 1/2 Routed, Turn 2 HITL, HITL Turn, Form ID, and
// Category columns, missed by the first pass since it lives in a different
// component/file.
describe("buildEvalResultsCsvRows — HITL/turn column gating (BTGAI-2804)", () => {
  const noFlags = () => [];

  it("omits HITL/turn columns for a routing_quality report", () => {
    const run = buildRun({
      eval_type: "routing_quality",
      turn1_routed_skills: ["hr-policy"],
      turn2_hitl_type: "tool_approval",
    });

    const { header, rows } = buildEvalResultsCsvRows(
      [{ row: run, rowNum: 1 }],
      "routing_quality",
      noFlags,
    );

    expect(header).not.toContain("Turn 1 Routed");
    expect(header).not.toContain("Turn 2 HITL");
    expect(header).not.toContain("HITL Turn");
    expect(header).not.toContain("Form ID");
    expect(header).not.toContain("Category");
    expect(rows[0]).not.toContain("tool_approval");
  });

  it("omits HITL/turn columns for a full_quality report", () => {
    const run = buildRun({
      eval_type: "full_quality",
      turn1_routed_skills: ["hr-policy"],
    });

    const { header } = buildEvalResultsCsvRows(
      [{ row: run, rowNum: 1 }],
      "full_quality",
      noFlags,
    );

    expect(header).not.toContain("Turn 1 Routed");
    expect(header).toContain("Relevance");
  });

  it("includes HITL/turn columns for a hitl_2turn report", () => {
    const run = buildRun({
      eval_type: "hitl_2turn",
      followup_message: "please proceed",
      turn1_routed_skills: ["hr-policy"],
      turn2_hitl_type: "tool_approval",
      turn2_hitl_form: "ticket-form",
    });

    const { header, rows } = buildEvalResultsCsvRows(
      [{ row: run, rowNum: 1 }],
      "hitl_2turn",
      noFlags,
    );

    expect(header).toContain("Turn 1 Routed");
    expect(header).toContain("Turn 2 HITL");
    expect(rows[0]).toContain("hr-policy");
    expect(rows[0]).toContain("tool_approval (ticket-form)");
  });
});
