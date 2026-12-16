import type { SkillResponse } from "@/lib/apiClient";
import { ownersFromSkill } from "../skill-form/ownership-prefill";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";

export function draftFromSkill(
  skill: SkillResponse,
  systemInstruction = "",
): ExpertAgentDraft {
  const utterances = (skill.utterances ?? []).map(
    (utterance) => utterance.utterance_text,
  );

  return {
    categoryId: skill.category_id ?? "",
    description: skill.skill_description ?? "",
    owners: ownersFromSkill(skill),
    selectedCollectionId: skill.collection_id ?? "",
    selectedToolIds: (skill.tools ?? []).map((tool) => tool.tool_id),
    skillName: skill.skill_name ?? "",
    systemInstruction,
    utterances,
  };
}
