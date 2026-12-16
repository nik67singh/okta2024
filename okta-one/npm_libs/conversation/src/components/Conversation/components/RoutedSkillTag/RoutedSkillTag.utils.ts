export const MAX_VISIBLE_SKILLS = 1;

export function formatRoutedSkillLabel(skillNames: string[]): string {
  const visibleSkills = skillNames.slice(0, MAX_VISIBLE_SKILLS);
  const remainingCount = skillNames.length - visibleSkills.length;

  return `${visibleSkills.join(", ")}${
    remainingCount > 0 ? ` +${remainingCount}` : ""
  }`;
}
