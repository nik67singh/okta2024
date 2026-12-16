import { Box, CircularProgress } from "@okta/odyssey-react-mui";

import { detailsDrawerTranslations } from "../translations";

export function DetailsDrawerLoadingState() {
  return (
    <Box
      aria-live="polite"
      role="status"
      sx={{ display: "flex", justifyContent: "center", py: 6 }}
    >
      <CircularProgress
        ariaLabel={detailsDrawerTranslations.loading.details()}
      />
    </Box>
  );
}
