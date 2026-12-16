import MuiBox from "@mui/material/Box";
import { Box } from "@okta/odyssey-react-mui";
import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { failures } from "./results-utils";
import { resultText as t } from "./translations";
import { sessionStyles as styles } from "./session.styles";

// The values the Question results table cuts off to one line, in full (BTGAI-3912): the question,
// the routing result, the failure flags and what a paused run asked. Shown in the row's expanded
// area where it can be read, selected and copied, which a hover tooltip does not allow.
export function QuestionDetailPanel({ row }: { row: ExperimentResultRow }) {
  const flags = failures(row)
    .map((key) => t(`questionFlag.${key}`))
    .join(" · ");
  const fields: [string, string | null | undefined][] = [
    [t("question"), row.question],
    [t("expected"), row.expected_skill],
    [t("actual"), row.routed_skills?.join(", ") || row.routed_skill],
    [t("failureMode"), flags],
    [t("hitl"), row.hitl_response?.trim()],
  ];
  return (
    // MUI's Box, not Odyssey's: Odyssey's drops aria-label, which leaves the list unnamed.
    <MuiBox
      component="dl"
      sx={styles.expandedRow}
      aria-label={row.question || t("question")}
    >
      {fields.map(([label, value]) => (
        <Box key={label}>
          <dt>{label}</dt>
          <dd>{value || t("missing")}</dd>
        </Box>
      ))}
    </MuiBox>
  );
}
