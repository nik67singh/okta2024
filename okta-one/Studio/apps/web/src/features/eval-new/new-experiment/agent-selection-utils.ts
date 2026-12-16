import type { SkillResponse } from "@/lib/apiClient";
import {
  isDeactivatedSkill,
  SKILL_READY_STATUS_VALUES,
} from "@/types/studio-status";
import { categoryOf } from "./agent-picker-utils";

export type SelectedAgent = Pick<
  SkillResponse,
  "skill_id" | "skill_name" | "source_skill_id"
> & { category?: string };

/** What the picker and the form keep about a chosen agent: enough to show its category and to
 *  tell which live agent it was cloned from, without re-reading the list. */
export const toSelectedAgent = (agent: SkillResponse): SelectedAgent => ({
  skill_id: agent.skill_id,
  skill_name: agent.skill_name,
  source_skill_id: agent.source_skill_id,
  category: categoryOf(agent),
});

/**
 * Splits the agent names a dataset expects into the agents that exist and the names that do not.
 * Names are matched exactly, as written (no case folding or fuzzy matching), so a near miss is
 * reported as missing instead of selecting the wrong agent. A deactivated agent is retired and
 * cannot be evaluated, so it counts as missing.
 */
export function matchExpectedAgents(
  expectedNames: readonly string[],
  skills: readonly SkillResponse[],
) {
  const byName = new Map<string, SkillResponse>();
  for (const skill of skills) {
    if (!isDeactivatedSkill(skill)) byName.set(skill.skill_name, skill);
  }
  const matched: SelectedAgent[] = [];
  const missing: string[] = [];
  for (const name of expectedNames) {
    const skill = byName.get(name);
    if (skill) matched.push(toSelectedAgent(skill));
    else missing.push(name);
  }
  return { matched, missing };
}

/**
 * The agents a run will leave out of routing because their clone is selected. Mirrors the server,
 * which drops a parent only when its clone is also in the pool, so this list tells the user what
 * will happen without blocking them from choosing it.
 *
 * A parent is listed only when it would otherwise take part: it is live (active), or the user
 * ticked it. A failed, retired or otherwise non-live parent that is not selected was never going
 * to be routed, so naming it would be misleading (BTGAI-4173). A deactivated parent is never
 * listed: it cannot be evaluated at all.
 */
export function counterpartAgents(
  selected: readonly (Pick<SelectedAgent, "source_skill_id"> &
    Partial<Pick<SelectedAgent, "skill_id">>)[],
  skills: readonly SkillResponse[],
) {
  const parentIds = new Set(
    selected.flatMap((agent) =>
      agent.source_skill_id ? [agent.source_skill_id] : [],
    ),
  );
  const selectedIds = new Set(
    selected.flatMap((agent) => (agent.skill_id ? [agent.skill_id] : [])),
  );
  return skills.filter(
    (skill) =>
      parentIds.has(skill.skill_id) &&
      !isDeactivatedSkill(skill) &&
      (isLiveSkill(skill) || selectedIds.has(skill.skill_id)),
  );
}

/** Live, in the sense of being routed for real users today. */
function isLiveSkill(skill: Pick<SkillResponse, "status">) {
  return (SKILL_READY_STATUS_VALUES as readonly string[]).includes(
    skill.status?.trim().toLowerCase() ?? "",
  );
}

/** Expected names the current selection does not cover: never found, or removed by the user. */
export function uncoveredExpectedNames(
  expectedNames: readonly string[],
  selected: readonly Pick<SelectedAgent, "skill_name">[],
) {
  const chosen = new Set(selected.map((agent) => agent.skill_name));
  return expectedNames.filter((name) => !chosen.has(name));
}
