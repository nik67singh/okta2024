import type {
  CollisionOwnerResponse,
  SkillOwnerResponse,
  SkillResponse,
} from "@/lib/apiClient";
import { translate } from "@/locales/translator";
import {
  getOwnerSummary as getSharedOwnerSummary,
  getOwnersText,
  type OwnerSummary,
} from "@/components/common/ownership/owner-summary";

type Owner = SkillOwnerResponse | CollisionOwnerResponse;

export type SkillOwnerSource = {
  owners?: readonly Owner[];
  created_by?: SkillResponse["created_by"];
};

// Agents adapt their owner objects and creator to the shared summary, so the
// agents views keep their existing helper names and call sites.
export function getOwnerSummary(skill: SkillOwnerSource): OwnerSummary {
  return getSharedOwnerSummary({
    owners: skill.owners,
    createdBy: skill.created_by,
    unknownLabel: translate("studio.common.owners.unknown"),
  });
}

export function getSkillOwnersText(skill: SkillOwnerSource): string {
  return getOwnersText(getOwnerSummary(skill).ownerNames);
}

export function getSkillOwnerNames(skill: SkillOwnerSource): string[] {
  return getOwnerSummary(skill).ownerNames;
}
