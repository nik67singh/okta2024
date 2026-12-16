import { MIN_EXPERT_AGENT_UTTERANCES } from "../create-expert-agent-new/constants";
import { createExpertAgentNewTranslations as t } from "../create-expert-agent-new/translations";
import type {
  ExpertAgentDraft,
  ProfileErrors,
} from "../create-expert-agent-new/types";

export function getEditProfileErrors(data: ExpertAgentDraft): ProfileErrors {
  const errors: ProfileErrors = {};
  if (!data.skillName.trim()) errors.skillName = t.validation.expertAgentName();
  if (!data.description.trim()) errors.description = t.validation.description();
  if (!data.categoryId.trim()) errors.categoryId = t.validation.category();
  if (!data.systemInstruction.trim()) {
    errors.systemInstruction = t.validation.systemInstruction();
  }
  return errors;
}

export function hasRequiredUtterances(data: ExpertAgentDraft): boolean {
  return (
    data.utterances.filter((utterance) => utterance.trim()).length >=
    MIN_EXPERT_AGENT_UTTERANCES
  );
}

export function canSaveEditDraft(data: ExpertAgentDraft): boolean {
  return (
    Object.keys(getEditProfileErrors(data)).length === 0 &&
    hasRequiredUtterances(data)
  );
}
