import { OwnerCell } from "@/components/common/ownership/OwnerCell";
import { getOwnerSummary, type SkillOwnerSource } from "./skill-owners";

export function SkillOwnerCell({ skill }: { skill: SkillOwnerSource }) {
  const { ownerName, ownerNames } = getOwnerSummary(skill);
  return (
    <OwnerCell
      ownerName={ownerName}
      ownerNames={ownerNames}
    />
  );
}
