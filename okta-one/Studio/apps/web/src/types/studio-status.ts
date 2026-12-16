import type {
  RunRoutingEvalRequest,
  CollectionTransitionIn,
  CreateToolRequest,
  DataSourceTransitionIn,
  DigitalCoworkerResponse,
  SkillResponse,
  SkillStatus as GeneratedSkillStatus,
  ToolResponse,
  ToolStatus as GeneratedToolStatus,
} from "@/lib/apiClient";
import type { StatusProps } from "@okta/odyssey-react-mui";

// The generated `ToolStatus` enum. Typing the list and the label/severity maps against it makes a
// status the API adds or drops a compile error here rather than a silently unlabeled pill.
export type ToolApiStatus = GeneratedToolStatus;
export type ToolStatus = ToolApiStatus;
export type KnownToolStatus = ToolStatus;

export const TOOL_STATUS_VALUES = [
  "active",
  "pending",
  "disabled",
] as const satisfies readonly ToolStatus[];

export type DigitalCoworkerApiStatus = NonNullable<
  DigitalCoworkerResponse["status"]
>;

export const DIGITAL_COWORKER_STATUS = {
  active: "active",
  pending: "pending",
  inactive: "inactive",
} as const satisfies Record<string, DigitalCoworkerApiStatus>;
export type DigitalCoworkerStatus =
  (typeof DIGITAL_COWORKER_STATUS)[keyof typeof DIGITAL_COWORKER_STATUS];

// Eval endpoints currently expose untyped responses in OpenAPI.
export const EVAL_STATUS = {
  running: "running",
  completed: "completed",
  error: "error",
  cancelled: "cancelled",
} as const;

// A run that is waiting, working or being stopped. Its row changes without the user doing anything,
// so lists of runs keep refreshing while one is in this state.
export const LIVE_RUN_STATUS_VALUES = [
  "queued",
  "running",
  "cancelling",
] as const;
export const isLiveRunStatus = (status: string | null | undefined) =>
  (LIVE_RUN_STATUS_VALUES as readonly string[]).includes(status ?? "");

export const EXPERIMENT_STATUS = {
  pass: "pass",
  fail: "fail",
  running: "running",
  cancelling: "cancelling",
  error: "error",
  cancelled: "cancelled",
  notScored: "not_scored",
} as const;
export type ExperimentStatus =
  (typeof EXPERIMENT_STATUS)[keyof typeof EXPERIMENT_STATUS];

export const EVAL_PASS_CRITERIA = {
  routing: 0.8,
  correctness: 0.8,
  hallucinationRate: 0.2,
} as const;

export const EVAL_METHOD_VALUES = [
  "routing_quality",
  "full_quality",
  "hitl_2turn",
] as const satisfies readonly NonNullable<RunRoutingEvalRequest["eval_type"]>[];
export type EvalMethod = (typeof EVAL_METHOD_VALUES)[number];

export function getStudioStatusSeverity(
  status: string,
): StatusProps["severity"] {
  switch (status.trim().toLowerCase()) {
    case "active":
    case "approved":
    case "ready":
    case "healthy":
      return "success";
    case "pending":
    case "inactive":
      return "warning";
    case "disabled":
    case "error":
    case "failed":
    case "rejected":
      return "error";
    case "discovering":
      return "info";
    default:
      return "default";
  }
}

export type ToolApiAuthMethod = NonNullable<
  CreateToolRequest["authMethod"] | ToolResponse["authMethod"]
>;

export const TOOL_AUTH_METHOD_VALUES = [
  "none",
  "m2m_auth0",
  "okta_bearer",
  "okta_workload",
  "okta_agent_delegated",
  "api_key",
] as const satisfies readonly ToolApiAuthMethod[];
export type ToolAuthMethod = (typeof TOOL_AUTH_METHOD_VALUES)[number];

// The generated `SkillStatus` enum. See ToolApiStatus for why the list and maps are typed
// against it.
export type SkillApiStatus = GeneratedSkillStatus;

// A retired ("Deactivated") Expert Agent (BTGAI-3776). Stored as `deactivated` under the
// promotion-path lifecycle (BTGAI-2320); the agent is read-only and is kept out of Play and evals.
export const SKILL_DEACTIVATED_STATUS =
  "deactivated" as const satisfies SkillApiStatus;

export const SKILL_STATUS_VALUES = [
  "draft",
  "staging",
  "pending",
  "active",
  "deactivated",
  "failed",
] as const satisfies readonly SkillApiStatus[];
export type SkillStatus = SkillApiStatus;
export type KnownSkillStatus = SkillStatus;

// Mirrors the backend lifecycle guard (apps/api/skills/status.py): only a
// draft agent accepts edits; every other status locks the agent.
export const SKILL_LOCKED_STATUS_VALUES = [
  "staging",
  "pending",
  "active",
  "deactivated",
  "failed",
] as const satisfies readonly SkillApiStatus[];

export function isSkillStatusEditable(
  status: string | null | undefined,
): boolean {
  const normalized = status?.trim().toLowerCase() || "draft";
  return !(SKILL_LOCKED_STATUS_VALUES as readonly string[]).includes(
    normalized,
  );
}

// Statuses that are live and usable in evals/play.
export const SKILL_READY_STATUS_VALUES = [
  "active",
] as const satisfies readonly SkillApiStatus[];

export const SKILL_LISTING_STATUS_FILTER_VALUES = SKILL_STATUS_VALUES;

// Clone is offered in Staging, Pending, Active and Failed.
export const SKILL_CLONEABLE_STATUS_VALUES = [
  "staging",
  "pending",
  "active",
  "failed",
] as const satisfies readonly SkillApiStatus[];
export type SkillListingStatusFilter =
  (typeof SKILL_LISTING_STATUS_FILTER_VALUES)[number];

export function isDeactivatedSkill(skill: Pick<SkillResponse, "status">) {
  return skill.status?.trim().toLowerCase() === SKILL_DEACTIVATED_STATUS;
}

/**
 * The ids from `ids` that the loaded `skills` identify as deactivated. An id the list does not
 * mention is never in the result, so an unavailable or partial list cannot wipe a restored
 * selection: only skills known to be retired are dropped.
 */
export function deactivatedSkillIds(
  skills: readonly Pick<SkillResponse, "skill_id" | "status">[] | undefined,
  ids: Iterable<string>,
) {
  const wanted = new Set(ids);
  return new Set(
    (skills ?? [])
      .filter(
        (skill) => wanted.has(skill.skill_id) && isDeactivatedSkill(skill),
      )
      .map((skill) => skill.skill_id),
  );
}

export type RagApiStatus = NonNullable<
  DataSourceTransitionIn["status"] | CollectionTransitionIn["status"]
>;

export const RAG_STATUS_VALUES = [
  "active",
  "approved",
  "archived",
  "draft",
  "inactive",
  "pending",
  "pending_review",
  "ready",
  "rejected",
] as const satisfies readonly RagApiStatus[];
export type RagStatus = (typeof RAG_STATUS_VALUES)[number];

// Mirrors the backend's VALID_TRANSITIONS map (apps/api/rag/routes.py): only
// "draft" and "rejected" data sources/collections permit owner edits and a
// resubmit. Keep this in sync with that map rather than re-deriving it here.
export const RAG_EDITABLE_STATUS_VALUES = [
  "draft",
  "rejected",
] as const satisfies readonly RagApiStatus[];

export function isRagStatusEditable(
  status: string | null | undefined,
): boolean {
  return (RAG_EDITABLE_STATUS_VALUES as readonly string[]).includes(
    status ?? "",
  );
}

// RAG lifecycle labels (TDIENG-289): backend review states collapse into four
// display statuses. Transitions, editability, and stored values are unchanged.
export const RAG_DISPLAY_STATUSES = [
  "draft",
  "pending",
  "active",
  "failed",
] as const;
export type RagDisplayStatus = (typeof RAG_DISPLAY_STATUSES)[number];

const DISPLAY_STATUS_BY_BACKEND_STATUS = new Map<string, RagDisplayStatus>([
  ["draft", "draft"],
  // TODO: map `inactive` and `archived` once the lifecycle defines labels for them.
  // Until then they fall back to the raw backend value.
  ["pending_review", "pending"],
  ["pending", "pending"],
  // Review passed but ingestion is still running, so the data source is not Active yet.
  ["approved", "pending"],
  ["active", "active"],
  ["ready", "active"],
  ["rejected", "failed"],
  // Filter options pass display keys back through this lookup, so they must resolve too.
  ["failed", "failed"],
]);

export function toRagDisplayStatus(
  status: string | null | undefined,
): RagDisplayStatus | undefined {
  const normalized = status?.trim().toLowerCase();
  if (!normalized) return undefined;
  return DISPLAY_STATUS_BY_BACKEND_STATUS.get(normalized);
}

// Odyssey severity for each lifecycle status, shared by every RAG status view.
export const RAG_DISPLAY_STATUS_SEVERITIES: Record<
  RagDisplayStatus,
  StatusProps["severity"]
> = {
  active: "success",
  draft: "default",
  failed: "error",
  pending: "warning",
};
