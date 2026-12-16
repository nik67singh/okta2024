"use client";

import { Box, CircularProgress, Paragraph } from "@okta/odyssey-react-mui";
import { sessionStyles } from "@/features/eval-new/experiment-detail/session.styles";

export default function Loading() {
  return (
    <Box
      role="status"
      sx={sessionStyles.loading}
    >
      <CircularProgress ariaLabel="Loading experiment details" />
      <Paragraph>Loading experiment details</Paragraph>
    </Box>
  );
}
