import {
  isOktaEmail,
  ownerFromEmail,
  type OwnershipUser,
} from "../ownership-section";
import type { SkillResponse, SkillOwnerResponse } from "@/lib/apiClient";

export function ownerFromCreatedBy(createdBy: string | null): OwnershipUser[] {
  const value = createdBy?.trim();
  if (!value || !isOktaEmail(value)) return [];
  return [ownerFromEmail(value, { isCreator: true })];
}

export function ownersFromSkill(
  skill: Pick<SkillResponse, "created_by"> & {
    owners?: Pick<SkillOwnerResponse, "email">[] | null;
  },
): OwnershipUser[] {
  const creatorOwners = ownerFromCreatedBy(skill.created_by ?? null);
  const creatorEmail = creatorOwners[0]?.email;

  const fromOwners = (skill.owners ?? [])
    .map((owner) => owner.email.trim().toLowerCase())
    .filter((email) => email.length > 0 && email !== creatorEmail)
    .map((email) => ownerFromEmail(email));

  if (creatorOwners.length > 0) return [...creatorOwners, ...fromOwners];
  return fromOwners;
}
