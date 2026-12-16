import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { failures } from "./results-utils";
import { questionStatus } from "./diagnostic-model";
import { resultText as t } from "./translations";

export type RetrievedDocument = {
  title: string;
  uri: string;
  excerpt: string;
};

// What the question detail drawer shows for one result row (BTGAI-3309). Kept apart from the
// component so the wording and the counts can be tested without rendering.

/** A document the agent retrieved, with the excerpt it came with. Entries that are not objects, or
 *  that carry neither a title nor an address, are dropped. */
export function retrievedDocuments(
  row: ExperimentResultRow,
): RetrievedDocument[] {
  const documents: RetrievedDocument[] = [];
  for (const entry of row.kendra_context?.source_docs ?? []) {
    if (!entry || typeof entry !== "object") continue;
    const doc = entry as Record<string, unknown>;
    const text = (value: unknown) =>
      typeof value === "string" ? value.trim() : "";
    const uri = text(doc.uri);
    const title = text(doc.title) || uri;
    if (!title) continue;
    const key = `${title}|${uri}`;
    // One retrieved page can come back as several excerpts; they are listed under one document.
    const existing = documents.find(
      (known) => `${known.title}|${known.uri}` === key,
    );
    const excerpt = text(doc.excerpt);
    if (existing) {
      if (excerpt && !existing.excerpt.includes(excerpt))
        existing.excerpt = [existing.excerpt, excerpt]
          .filter(Boolean)
          .join("\n\n");
      continue;
    }
    documents.push({ title, uri, excerpt });
  }
  return documents;
}

/** "4 documents", counted from what was retrieved. */
export function retrievedSummary(row: ExperimentResultRow) {
  const documents = retrievedDocuments(row).length;
  if (!documents) return t("contextNone");
  return t(documents === 1 ? "contextOne" : "contextMany", {
    count: documents,
  });
}

/** The citations the agent attached to its answer: a title, and the address when it has one. */
export function retrievedCitations(row: ExperimentResultRow) {
  return (row.citations ?? [])
    .map((citation) => ({
      title: citation.title?.trim() || citation.uri?.trim() || "",
      uri: citation.uri?.trim() || "",
    }))
    .filter((citation) => citation.title);
}

/** The header of the Retrieved Context section of a 2-turn run: how many sources, or that only
 *  their links were kept. */
export function hitlContextHeader(row: ExperimentResultRow) {
  const documents = retrievedDocuments(row);
  if (!documents.length) return t("retrievedContext");
  return documents.some((doc) => doc.excerpt)
    ? t("hitlContextRefs", { count: documents.length })
    : t("hitlContextLinks");
}

/** The verdict at the top: derived from the scores and flags we have, since the grader's own
 *  sentence is not stored. It states the outcome and the one or two facts behind it. */
export function evaluationSummary(
  row: ExperimentResultRow,
  evalType?: string | null,
) {
  if (isHitlRun(evalType) && row.hitl_interrupted && row.hitl_turn)
    return hitlSummary(row);
  const status = questionStatus(row);
  if (status === "success") return t("summarySuccess");
  if (status === "failed") {
    const reasons = failures(row).map((key) =>
      t(`questionFlag.${key}`).toLocaleLowerCase(),
    );
    return reasons.length
      ? t("summaryFailed", { reasons: reasons.join(", ") })
      : t("summaryFailedNoReason");
  }
  return t("summaryUnscored");
}

function hitlSummary(row: ExperimentResultRow) {
  return t("summaryHitl", { turn: row.hitl_turn ?? 0 });
}

export type DrawerMetric = { label: string; value: string };

/** The fact under the thread id: which coworker skill the question was written for. */
export function standardMetadata(row: ExperimentResultRow): DrawerMetric[] {
  const name = row.expected_skill?.trim();
  return [
    {
      label: t("evalIdTitle"),
      value: name ? t("evalTitleValue", { name }) : t("missing"),
    },
  ];
}

/** The facts for a 2-turn HITL run: where the gate fired, and what kind it was. */
export function hitlMetadata(row: ExperimentResultRow): DrawerMetric[] {
  const gate = row.turn2_hitl_type?.trim();
  return [
    {
      label: t("hitlOutcome"),
      value: row.hitl_interrupted ? t("hitlReached") : t("hitlNotReached"),
    },
    {
      label: t("gateTurn"),
      value: row.hitl_turn
        ? t("turnNumber", { turn: row.hitl_turn })
        : t("missing"),
    },
    {
      label: t("gateType"),
      value: gate ? t(`gateKind.${gate}`) : t("missing"),
    },
  ];
}

/** Where the question was routed, for a 2-turn run: the match, the skills, and each turn's routing. */
export function routingDiagnostics(row: ExperimentResultRow): DrawerMetric[] {
  const list = (values: string[] | null | undefined) =>
    values?.length ? values.join(", ") : t("notRecorded");
  return [
    {
      label: t("routingMatch"),
      value:
        row.match == null
          ? t("notRecorded")
          : row.match
            ? t("routingMatched")
            : t("routingMismatched"),
    },
    { label: t("errorLabel"), value: row.error?.trim() || t("notRecorded") },
    {
      label: t("expected"),
      value: row.expected_skill?.trim() || t("notRecorded"),
    },
    {
      label: t("actual"),
      value: list(
        row.routed_skills?.length
          ? row.routed_skills
          : row.routed_skill
            ? [row.routed_skill]
            : [],
      ),
    },
    { label: t("turn1Routed"), value: list(row.turn1_routed_skills) },
    { label: t("turn2Routed"), value: list(row.turn2_routed_skills) },
  ];
}

/** The 2-turn HITL layout belongs to a run evaluated as `hitl_2turn`. It is decided by the run, not
 *  by the row: the backend copies a dataset's `followup_message` onto every row, but only a 2-turn
 *  run ever sends it, so inferring the layout from that text would show an unsent follow-up and hide
 *  the reference answer, the score reasons and the thread id of an ordinary run. */
export const HITL_EVAL_TYPE = "hitl_2turn";
export function isHitlRun(evalType: string | null | undefined) {
  return evalType === HITL_EVAL_TYPE;
}

/** "Question #3 · first words of the question", for the drawer title. */
export function drawerTitle(index: number, row: ExperimentResultRow) {
  const question = row.question?.trim();
  return question
    ? t("drawerTitle", { number: index + 1, title: question })
    : t("drawerTitleBare", { number: index + 1 });
}

/** Long answers are shown cut off, with the whole text one click away. */
export const ANSWER_PREVIEW_LENGTH = 220;
/** The evaluator's reasons run longer than an answer; about four lines are shown before "View More". */
export const REASON_PREVIEW_LENGTH = 480;
export function previewOf(text: string, length = ANSWER_PREVIEW_LENGTH) {
  const trimmed = text.trim();
  if (trimmed.length <= length) return { text: trimmed, isCut: false };
  return { text: `${trimmed.slice(0, length).trimEnd()}…`, isCut: true };
}

/** One reason for "Copy all details": the checklist items when there are any, then the evaluator's
 *  own text, so nothing the drawer can show is lost from the copy. */
function reasonLines(
  heading: string,
  text: string | null | undefined,
  rows: ChecklistRow[] | null,
) {
  return [
    `${t(heading)}: ${text?.trim() || t("notRecorded")}`,
    ...(rows ?? []).map(
      (item) =>
        `  - ${item.statusText}: ${item.label}${item.note ? ` (${item.note})` : ""}`,
    ),
  ];
}

/** Everything in the drawer as plain text, for "Copy all details". It follows the same layout the
 *  drawer shows: a 2-turn run exports its approval prompt, routing diagnostics and citations, and an
 *  ordinary run exports the score reasons. */
export function detailsAsText(
  index: number,
  row: ExperimentResultRow,
  experimentName?: string,
  evalType?: string | null,
) {
  const isHitl = isHitlRun(evalType);
  const documents = retrievedDocuments(row);
  const list = (label: string, items: DrawerMetric[]) =>
    items.map((item) => `${label}${item.label}: ${item.value}`);
  const lines = [
    drawerTitle(index, row),
    `${t("evaluationSummary")}: ${evaluationSummary(row, evalType)}`,
    ...(row.thread_id && !isHitl ? [`${t("threadId")}: ${row.thread_id}`] : []),
    ...(experimentName ? [`${t("experiment")}: ${experimentName}`] : []),
    ...list("", isHitl ? hitlMetadata(row) : standardMetadata(row)),
    "",
    `${t("userQuestion")}: ${row.question ?? t("missing")}`,
    `${t("agentAnswer")}: ${row.agent_answer?.trim() || t("notRecorded")}`,
    isHitl
      ? `${t("followUp")}: ${row.followup_message?.trim() || t("notRecorded")}`
      : `${t("reference")}: ${row.reference_answer?.trim() || t("notRecorded")}`,
    "",
    ...(isHitl
      ? [
          `${t("recordedApprovalPrompt")}: ${row.hitl_response?.trim() || t("notRecorded")}`,
          "",
          `${t("routingDiagnostics")}:`,
          ...list("  ", routingDiagnostics(row)),
        ]
      : [
          ...reasonLines(
            "correctnessReason",
            row.correctness_reason,
            checklistRows(row, "correctness"),
          ),
          ...reasonLines(
            "hallucinationReason",
            row.hallucination_reason,
            checklistRows(row, "hallucination"),
          ),
          // The error message is not part of the scores; a failed or timed-out question keeps it.
          ...(row.error?.trim()
            ? [`${t("errorLabel")}: ${row.error.trim()}`]
            : []),
        ]),
    "",
    `${t("retrievedContext")}: ${retrievedSummary(row)}`,
    ...(isHitl
      ? [
          `${t("citations")}:`,
          ...(retrievedCitations(row).length
            ? retrievedCitations(row).map(
                (citation) =>
                  `  - ${citation.title}${citation.uri ? ` (${citation.uri})` : ""}`,
              )
            : [`  ${t("notRecorded")}`]),
          `${t("sourceDocuments")}:`,
        ]
      : []),
    ...documents.flatMap((doc, position) => [
      `- ${isHitl ? `[${position + 1}] ` : ""}${doc.title}${doc.uri ? ` (${doc.uri})` : ""}`,
      ...(doc.excerpt ? [`  ${doc.excerpt.replace(/\n+/g, " ")}`] : []),
    ]),
  ];
  return lines.join("\n");
}

export type ChecklistKind = "correctness" | "hallucination";
export type ChecklistStatus = "pass" | "fail" | "info";
export type ChecklistRow = {
  label: string;
  status: ChecklistStatus;
  /** The word shown beside the icon, so the verdict is never carried by colour alone. */
  statusText: string;
  note: string;
};

/** The reasoning as checklist rows, or null when there is none to show (older runs, or the
 *  structuring step failed), in which case the drawer shows the plain text. A status this client
 *  does not know is shown as a neutral note instead of being dropped or guessed. */
export function checklistRows(
  row: ExperimentResultRow,
  kind: ChecklistKind,
): ChecklistRow[] | null {
  const items =
    kind === "correctness"
      ? row.correctness_checklist
      : row.hallucination_checklist;
  const rows = (items ?? [])
    .filter((item) => item.label.trim())
    .map((item): ChecklistRow => {
      const status: ChecklistStatus =
        item.status === "pass" || item.status === "fail" ? item.status : "info";
      const wording =
        kind === "hallucination"
          ? { pass: "claimPass", fail: "claimFail", info: "checklistInfo" }
          : {
              pass: "checklistPass",
              fail: "checklistFail",
              info: "checklistInfo",
            };
      return {
        label: item.label.trim(),
        status,
        statusText: t(wording[status]),
        note: item.note?.trim() ?? "",
      };
    });
  return rows.length ? rows : null;
}
