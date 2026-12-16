import { useId, useMemo } from "react";
import { Accordion, AccordionDetails, AccordionSummary } from "@mui/material";
import { Box, Support } from "@okta/odyssey-react-mui";
import { ChevronDownIcon } from "@okta/odyssey-react-mui/icons";
import type { SkillResponse } from "@/lib/apiClient";
import type { UtteranceCollisionMatches } from "../edit-expert-agent-new/collision-matches";
import { ReadOnlyUtterancesTable } from "../edit-expert-agent-new/ReviewUtterances";
import { expertAgentsTranslations as t } from "./translations";
import { expertAgentsBrowseStyles as styles } from "./index.styles";

const EMPTY_COLLISION_MATCHES: UtteranceCollisionMatches = {};

export function ExpertAgentUtterances({
  skill,
  isExpanded,
  onExpandedChange,
}: {
  skill: SkillResponse;
  isExpanded: boolean;
  onExpandedChange: (expanded: boolean) => void;
}) {
  const id = useId();
  // Collision checking is not run in the view drawer (BTGAI-3404) -- results aren't
  // persisted anywhere, so re-running the check every time the drawer opens was pure
  // waste. The Collision column would then always show as unchecked here, so it's
  // hidden entirely rather than displaying a permanently dead state; the edit flow's
  // own explicit "Check collisions" button (use-collision-check.ts) is unaffected.
  const utterances = useMemo(
    () =>
      (skill.utterances ?? [])
        .map((row) => row.utterance_text.trim())
        .filter(Boolean),
    [skill.utterances],
  );
  const label = `${t.accordions.sampleUtterances()} (${utterances.length})`;
  return (
    <Box sx={styles.utterances}>
      <Accordion
        data-ods-variant="default"
        disableGutters
        expanded={isExpanded}
        onChange={(_, expanded) => onExpandedChange(expanded)}
      >
        <AccordionSummary
          id={`${id}-header`}
          aria-controls={`${id}-content`}
          aria-label={label}
          expandIcon={<ChevronDownIcon />}
        >
          <Box sx={styles.utteranceHeading}>
            <Support component="div">{label}</Support>
          </Box>
        </AccordionSummary>
        <AccordionDetails aria-labelledby={`${id}-header`}>
          <ReadOnlyUtterancesTable
            utterances={utterances}
            persistedUtterances={skill.utterances ?? undefined}
            collisionMatches={EMPTY_COLLISION_MATCHES}
            hasCheckedCollisions={false}
            showCollisionColumn={false}
          />
        </AccordionDetails>
      </Accordion>
    </Box>
  );
}
