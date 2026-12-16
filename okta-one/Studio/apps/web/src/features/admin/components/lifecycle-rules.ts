import type { SkillResponse } from "@/lib/apiClient";
import { isDeactivatedSkill, type SkillStatus } from "@/types/studio-status";
import { parseSkillStatus } from "@/features/skills/skill-status";

export function statusOf(skill: Pick<SkillResponse, "status">) {
  return skill.status?.trim().toLowerCase() || "draft";
}

// These mirror the server's rules so an action is only offered when it can succeed. The server
// re-checks every one, because the list may be stale by the time someone clicks.
const ACTIVATABLE_STATUSES: ReadonlySet<SkillStatus> = new Set([
  "draft",
  "pending",
]);
const DRAFTABLE_STATUSES: ReadonlySet<SkillStatus> = new Set([
  "active",
  "pending",
  "staging",
]);

/** An unknown status is never offered a lifecycle action. */
function hasStatusIn(
  skill: Pick<SkillResponse, "status">,
  statuses: ReadonlySet<SkillStatus>,
) {
  const status = parseSkillStatus(skill);
  return status !== undefined && statuses.has(status);
}

/** Deactivate works from any live status; there is nothing to do for one already retired. */
export function canDeactivate(skill: SkillResponse) {
  return !isDeactivatedSkill(skill);
}

export function canReactivate(skill: SkillResponse) {
  return isDeactivatedSkill(skill);
}

export function canMakeActive(skill: SkillResponse) {
  return hasStatusIn(skill, ACTIVATABLE_STATUSES);
}

export function canMakeDraft(skill: SkillResponse) {
  return hasStatusIn(skill, DRAFTABLE_STATUSES);
}

export function canMoveToStaging(skill: SkillResponse) {
  return parseSkillStatus(skill) === "draft";
}

export function canSubmitForReview(skill: SkillResponse) {
  return parseSkillStatus(skill) === "staging";
}

/** Failed is only a review outcome, so it is offered for a skill that is in review. */
export function canMarkFailed(skill: SkillResponse) {
  return parseSkillStatus(skill) === "pending";
}

/**
 * The still-active agent that making `skill` active would replace, if any. Only an active parent
 * is replaced; a missing, draft or deactivated one leaves nothing to swap.
 */
export function replacedParent(skill: SkillResponse, all: SkillResponse[]) {
  if (!skill.source_skill_id) return undefined;
  const parent = all.find(
    (candidate) => candidate.skill_id === skill.source_skill_id,
  );
  return parent && parseSkillStatus(parent) === "active" ? parent : undefined;
}
