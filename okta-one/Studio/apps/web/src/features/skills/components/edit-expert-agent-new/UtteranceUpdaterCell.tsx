import { Box } from "@mui/material";
import { PlainTextTooltip } from "@/components/common/listing";
import { editUtterancesStepStyles as styles } from "./index.styles";

export function UtteranceUpdaterCell({ value }: { value?: string | null }) {
  return value?.trim() ? (
    <Box sx={styles.updaterText}>
      <PlainTextTooltip
        placement="bottom"
        text={value}
      >
        {value}
      </PlainTextTooltip>
    </Box>
  ) : (
    <Box sx={styles.uncheckedCollision}>-</Box>
  );
}
