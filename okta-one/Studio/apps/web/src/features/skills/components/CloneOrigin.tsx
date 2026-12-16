import { Link } from "@okta/odyssey-react-mui";
import type { SkillResponse } from "@/lib/apiClient";
import { translate } from "@/locales/translator";

export function CloneOrigin({
  skill,
}: {
  skill: Pick<SkillResponse, "source_skill_id" | "source_skill_name">;
}) {
  if (!skill.source_skill_id || !skill.source_skill_name) return null;
  return (
    <>
      {translate("studio.expertAgents.cloneOrigin")}{" "}
      <Link
        href={`/coworker-skills/${skill.source_skill_id}`}
        target="_blank"
        rel="noopener noreferrer"
      >
        {skill.source_skill_name}
      </Link>
    </>
  );
}
