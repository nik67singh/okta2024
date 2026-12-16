import Tooltip from "@mui/material/Tooltip";
import { Box, Link } from "@okta/odyssey-react-mui";
import { PlainTextTooltip } from "@/components/common/listing";
import type { DatasetExperiment } from "@/lib/studioApi/eval-datasets";
import { useExperimentConfigurationValues } from "./useExperimentConfigurationValues";
import { DetailMissingValue } from "./DetailTableFeedback";
import { experimentStyles as styles } from "./datasets.styles";

export function ExperimentConfigurationCell({
  experiment,
  field,
  agentHref,
}: {
  experiment: DatasetExperiment;
  field: "metrics" | "agents";
  agentHref?: string;
}) {
  const {
    method,
    ids,
    names,
    skillLabels: agentNames,
  } = useExperimentConfigurationValues(experiment, field);
  if (field === "metrics") {
    // One line with an ellipsis; the full label is on hover.
    return method ? (
      <PlainTextTooltip text={method}>{method}</PlainTextTooltip>
    ) : (
      <DetailMissingValue />
    );
  }
  if (!ids?.length && !names?.length) return <DetailMissingValue />;
  const count = ids?.length || names?.length || 0;
  const countLink = agentHref ? (
    <Link href={agentHref}>{count}</Link>
  ) : (
    <span>{count}</span>
  );
  return (
    <Tooltip
      describeChild
      title={
        <Box
          component="ul"
          sx={styles.agentList}
        >
          {agentNames.map((name, index) => (
            <li key={ids?.[index] ?? index}>{name}</li>
          ))}
        </Box>
      }
    >
      <span>{countLink}</span>
    </Tooltip>
  );
}
