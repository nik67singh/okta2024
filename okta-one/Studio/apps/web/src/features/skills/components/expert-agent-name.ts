import { apiClient } from "@/lib/apiClient";
import { createExpertAgentNewTranslations as t } from "./create-expert-agent-new/translations";

export const EXPERT_AGENT_NAME_CHECK_DELAY_MS = 2_000;
export const EXPERT_AGENT_NAME_MAX_LENGTH = 100;

export async function getExpertAgentNameError(
  name: string,
  skillId?: string,
  signal?: AbortSignal,
): Promise<string | undefined> {
  const trimmedName = name.trim();
  if (!trimmedName) return t.validation.expertAgentName();
  if (trimmedName.length > EXPERT_AGENT_NAME_MAX_LENGTH) {
    return t.validation.expertAgentNameTooLong();
  }

  try {
    const exists = await apiClient.skills.nameExists(
      { skill_name: trimmedName, exclude_skill_id: skillId },
      signal,
    );
    return exists ? t.validation.expertAgentNameExists() : undefined;
  } catch (error) {
    if (signal?.aborted) throw error;
    return t.validation.expertAgentNameCheckFailed();
  }
}
