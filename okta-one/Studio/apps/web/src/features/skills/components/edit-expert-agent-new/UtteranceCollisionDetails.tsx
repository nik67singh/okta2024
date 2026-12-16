import { Box } from "@mui/material";
import { Link, Paragraph, Status } from "@okta/odyssey-react-mui";
import { PlainTextTooltip } from "@/components/common/listing";
import type { UtteranceCollisionMatch } from "@/lib/apiClient";
import { SkillOwnerCell } from "../SkillOwnerCell";
import {
  severityForSimilarity,
  SEVERITY_BADGE_COLOR,
} from "./collision-matches";
import { editUtterancesStepStyles as styles } from "./index.styles";
import { editExpertAgentNewTranslations as t } from "./translations";

export function UtteranceCollisionDetails({
  collisions,
}: {
  collisions: readonly UtteranceCollisionMatch[];
}) {
  if (!collisions.length) return null;
  const agentCount = new Set(
    collisions.map((collision) => collision.matched_skill_id),
  ).size;
  const highSeverityAgentCount = new Set(
    collisions
      .filter(
        (collision) => severityForSimilarity(collision.similarity) === "high",
      )
      .map((collision) => collision.matched_skill_id),
  ).size;
  const hasHigh = highSeverityAgentCount > 0;
  const hasMedium = collisions.some(
    (collision) => severityForSimilarity(collision.similarity) === "medium",
  );
  // "mixed" only ever meant "high + medium co-occurring" historically -- a panel that's
  // low-only, or low+medium with no high, has its own single-tier title/description below
  // rather than being folded into "mixed" (which stays scoped to the high-collision case
  // the ticket's blocking-submission language is about).
  let severity: "high" | "medium" | "low" | "mixed" = hasHigh
    ? "high"
    : hasMedium
      ? "medium"
      : "low";
  if (hasHigh && hasMedium) severity = "mixed";

  return (
    <Box
      sx={[
        styles.conflictPanel,
        hasHigh
          ? styles.conflictPanelHigh
          : hasMedium
            ? styles.conflictPanelMedium
            : styles.conflictPanelLow,
      ]}
    >
      <Box sx={styles.conflictPanelBody}>
        <Box
          component="h4"
          sx={styles.conflictPanelTitle}
        >
          {t.collision.panelTitle(agentCount, severity)}
        </Box>
        <Paragraph>
          {hasHigh
            ? t.collision.panelDescriptionHigh(highSeverityAgentCount)
            : hasMedium
              ? t.collision.panelDescriptionMedium()
              : t.collision.panelDescriptionLow()}
        </Paragraph>
      </Box>
      <Box
        role="table"
        aria-label={t.review.collisionDetails()}
        sx={styles.conflictTable}
      >
        <Box
          role="row"
          sx={styles.conflictTableHead}
        >
          <Box role="columnheader">{t.table.collisionAgent()}</Box>
          <Box role="columnheader">{t.table.collisionUtterance()}</Box>
          <Box role="columnheader">{t.table.similarity()}</Box>
          <Box role="columnheader">{t.table.owners()}</Box>
        </Box>
        {collisions.map((collision) => (
          <Box
            key={JSON.stringify([
              collision.matched_skill_id,
              collision.matched_utterance_text,
            ])}
            sx={styles.conflictTableRow}
            role="row"
          >
            <Box role="cell">
              <Link
                href={`/coworker-skills/${encodeURIComponent(collision.matched_skill_id)}`}
                rel="noopener noreferrer"
                target="_blank"
              >
                {collision.matched_skill_name}
              </Link>
            </Box>
            <Box
              role="cell"
              sx={styles.conflictUtterance}
            >
              <PlainTextTooltip
                placement="bottom"
                text={collision.matched_utterance_text}
              >
                {collision.matched_utterance_text}
              </PlainTextTooltip>
            </Box>
            <Box
              role="cell"
              sx={styles.conflictSimilarity}
            >
              <Status
                label={`${severityForSimilarity(collision.similarity).toUpperCase()}: ${Math.round(collision.similarity * 100)}%`}
                severity={
                  SEVERITY_BADGE_COLOR[
                    severityForSimilarity(collision.similarity)
                  ]
                }
                variant="pill"
              />
            </Box>
            <Box
              role="cell"
              sx={styles.conflictOwners}
            >
              {collision.owners?.length ? (
                <SkillOwnerCell skill={collision} />
              ) : (
                t.collision.unchecked()
              )}
            </Box>
          </Box>
        ))}
      </Box>
    </Box>
  );
}
