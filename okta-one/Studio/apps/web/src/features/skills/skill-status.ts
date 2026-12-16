import type { StatusProps } from "@okta/odyssey-react-mui";
import { SKILL_STATUS_VALUES, type SkillStatus } from "@/types/studio-status";
import { expertAgentsTranslations as text } from "./components/skills-dashboard-new/translations";

const SKILL_STATUS_LABELS: Record<SkillStatus, () => string> = {
  active: text.status.active,
  deactivated: text.status.deactivated,
  draft: text.status.draft,
  failed: text.status.failed,
  pending: text.status.pending,
  staging: text.status.staging,
};

const SKILL_STATUS_FILTER_LABELS: Record<SkillStatus, () => string> = {
  active: text.filters.active,
  deactivated: text.filters.deactivated,
  draft: text.filters.draft,
  failed: text.filters.failed,
  pending: text.filters.pending,
  staging: text.filters.staging,
};

const SKILL_STATUS_SEVERITIES: Record<SkillStatus, StatusProps["severity"]> = {
  active: "success",
  deactivated: "default",
  draft: "default",
  failed: "error",
  pending: "warning",
  staging: "info",
};

export function isKnownSkillStatus(status: string): status is SkillStatus {
  return (SKILL_STATUS_VALUES as readonly string[]).includes(status);
}

export function isSkillStatusIn(
  status: string,
  values: readonly SkillStatus[],
): boolean {
  return (values as readonly string[]).includes(status);
}

/** The skill's status, normalized for lookups. A missing status is a new, unsaved draft. */
export function getSkillStatus(skill: { status?: string | null }) {
  return skill.status?.trim().toLowerCase() || "draft";
}

/**
 * The skill's status as a known `SkillStatus`, for lifecycle checks. Unlike getSkillStatus, an
 * unrecognized backend value is `undefined`, so a comparison against a status literal or a
 * `ReadonlySet<SkillStatus>` is type-checked and cannot match a misspelled or retired value.
 */
export function parseSkillStatus(skill: {
  status?: string | null;
}): SkillStatus | undefined {
  const status = getSkillStatus(skill);
  return isKnownSkillStatus(status) ? status : undefined;
}

/** Unknown backend strings are shown as-is so a newer status is still visible, just unstyled. */
export function getSkillStatusLabel(status: string) {
  if (isKnownSkillStatus(status)) return SKILL_STATUS_LABELS[status]();
  return status.trim() || text.status.draft();
}

export function getSkillStatusSeverity(
  status: string,
): StatusProps["severity"] {
  if (isKnownSkillStatus(status)) return SKILL_STATUS_SEVERITIES[status];
  return "default";
}

/** One listing filter option per status, in SKILL_STATUS_VALUES order. */
export function getSkillStatusFilterOptions(
  values: readonly SkillStatus[] = SKILL_STATUS_VALUES,
) {
  return values.map((status) => ({
    label: SKILL_STATUS_FILTER_LABELS[status](),
    value: status,
  }));
}
