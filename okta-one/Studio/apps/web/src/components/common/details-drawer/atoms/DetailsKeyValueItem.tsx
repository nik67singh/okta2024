import type { ReactNode } from "react";
import { Box } from "@okta/odyssey-react-mui";

import { detailsKeyValueStyles } from "../details-key-value.styles";

export function DetailsKeyValueItem({
  label,
  span,
  value,
}: {
  label: string;
  span?: "full";
  value: ReactNode;
}) {
  const isTextValue = typeof value === "string" || typeof value === "number";

  return (
    <Box
      component="div"
      sx={
        span === "full"
          ? [detailsKeyValueStyles.item, detailsKeyValueStyles.fullSpanItem]
          : detailsKeyValueStyles.item
      }
    >
      <Box
        component="dt"
        sx={detailsKeyValueStyles.label}
      >
        {label}
      </Box>
      <Box
        component="dd"
        sx={detailsKeyValueStyles.value}
      >
        {isTextValue ? (
          <Box
            component="span"
            sx={detailsKeyValueStyles.textValue}
          >
            {value}
          </Box>
        ) : (
          value
        )}
      </Box>
    </Box>
  );
}
