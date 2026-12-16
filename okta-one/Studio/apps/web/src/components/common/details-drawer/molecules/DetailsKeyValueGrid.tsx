import type { ReactNode } from "react";
import { Box } from "@okta/odyssey-react-mui";

import { detailsKeyValueStyles } from "../details-key-value.styles";

export function DetailsKeyValueGrid({ children }: { children: ReactNode }) {
  return (
    <Box
      component="dl"
      sx={detailsKeyValueStyles.grid}
    >
      {children}
    </Box>
  );
}
