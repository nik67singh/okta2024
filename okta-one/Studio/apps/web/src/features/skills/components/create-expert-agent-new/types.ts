import type { SkillCategoryResponse, UtteranceResponse } from "@/lib/apiClient";
import type { OwnershipUser } from "../ownership-section";

export type Category = SkillCategoryResponse;

export type ExpertAgentDraft = {
  categoryId: string;
  description: string;
  owners: OwnershipUser[];
  selectedCollectionId: string;
  selectedToolIds: string[];
  skillName: string;
  systemInstruction: string;
  utterances: string[];
  localUtteranceMetadata?: Record<
    string,
    Pick<UtteranceResponse, "created_by" | "updated_at">
  >;
};

export type ProfileField =
  "categoryId" | "description" | "skillName" | "systemInstruction";
export type ProfileErrors = Partial<Record<ProfileField, string>>;

export type RowSelectionState = Record<string, boolean>;
