import { FC } from "react";
import { Box, Typography } from "@okta/odyssey-react-mui";
import { styles } from "./Thinking.styles";

namespace Thinking {
  export interface Props {
    label?: string;
  }
}

export const Thinking: FC<Thinking.Props> = ({ label = "Thinking..." }) => (
  <Box sx={styles.root}>
    <Box
      aria-hidden="true"
      data-testid="thinking-dot-spinner"
      sx={styles.loader}
    />
    <Typography>{label}</Typography>
  </Box>
);
