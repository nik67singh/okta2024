import type { SxProps, Theme } from "@mui/material";
import { TypographyColorAction } from "@okta/odyssey-design-tokens";

export const ownerCellStyles = {
  additionalOwners: {
    color: TypographyColorAction,
  },
} satisfies Record<string, SxProps<Theme>>;
