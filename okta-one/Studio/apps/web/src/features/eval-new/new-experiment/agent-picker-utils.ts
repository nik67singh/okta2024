import type { DataGetDataType } from "@okta/odyssey-react-mui/labs";
import type { SkillResponse } from "@/lib/apiClient";
import { SKILL_READY_STATUS_VALUES } from "@/types/studio-status";
import { expertAgentsTranslations as text } from "@/features/skills/components/skills-dashboard-new/translations";
import {
  getSkillStatusLabel,
  getSkillStatusSeverity,
} from "@/features/skills/skill-status";
import { getSkillOwnerNames } from "@/features/skills/components/skill-owners";
import { MINE_FILTER_VALUE } from "@/features/eval-new/shared/filter-values";

export const statusOf = (agent: SkillResponse) =>
  agent.status?.trim().toLowerCase() || "unknown";
export const categoryOf = (agent: SkillResponse) =>
  agent.category_display_name?.trim() ||
  agent.category_name?.trim() ||
  text.common.uncategorized();
export function statusLabel(value: string) {
  if (value === "unknown") return text.common.unknown();
  return getSkillStatusLabel(value);
}
export const statusSeverity = getSkillStatusSeverity;
export function filterAgents(
  agents: SkillResponse[],
  { search, filters }: DataGetDataType,
  isMine: (agent: SkillResponse) => boolean = () => false,
) {
  const query = search?.trim().toLocaleLowerCase() || "";
  return agents.filter((agent) => {
    if (
      query &&
      !`${agent.skill_name} ${agent.skill_description}`
        .toLocaleLowerCase()
        .includes(query)
    )
      return false;
    return (filters ?? []).every((filter) => {
      const values = Array.isArray(filter.value)
        ? filter.value.map((value) =>
            typeof value === "string" ? value : value.value,
          )
        : filter.value
          ? [filter.value]
          : [];
      if (!values.length) return true;
      if (filter.id === "owner")
        return values.some((value) =>
          value === MINE_FILTER_VALUE
            ? isMine(agent)
            : getSkillOwnerNames(agent).includes(value),
        );
      if (filter.id === "status") {
        const status = statusOf(agent);
        return values.some((value) =>
          value === "active"
            ? (SKILL_READY_STATUS_VALUES as readonly string[]).includes(status)
            : status === value,
        );
      }
      return values.includes(categoryOf(agent));
    });
  });
}
