import MuiBox from "@mui/material/Box";
import { Box } from "@okta/odyssey-react-mui";
import type { DatasetExperiment } from "@/lib/studioApi/eval-datasets";
import { useExperimentConfigurationValues } from "./useExperimentConfigurationValues";
import { experimentStyles as styles } from "./datasets.styles";
import { detailText as t, formatDate } from "./detail-utils";

// The values the table cuts off to one line, in full (BTGAI-3912): a hover tooltip does not work
// on a touch screen and is easy to miss, so the expanded row shows the same text where it can be
// read, selected and copied.
export function ExperimentDetailPanel({
  experiment,
}: {
  experiment: DatasetExperiment;
}) {
  // The same resolution the table cells use, so a value that comes from the per-run lookup, or a
  // skill that only has an id, reads here exactly as it does in the table.
  const { method, skillLabels } = useExperimentConfigurationValues(experiment);
  const started = formatDate(experiment.start_time);
  const fields: [string, string | undefined][] = [
    [t("experiment"), experiment.name ?? undefined],
    [t("description"), experiment.description ?? undefined],
    [t("evaluationMetrics"), method],
    [t("agents"), skillLabels.length ? skillLabels.join(", ") : undefined],
    [t("runBy"), experiment.created_by ?? undefined],
    [t("created"), started === t("missing") ? undefined : started],
  ];
  return (
    // MUI's Box, not Odyssey's: Odyssey's drops aria-label, which leaves the list unnamed.
    <MuiBox
      component="dl"
      sx={styles.expandedRow}
      aria-label={experiment.name ?? t("experiment")}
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
