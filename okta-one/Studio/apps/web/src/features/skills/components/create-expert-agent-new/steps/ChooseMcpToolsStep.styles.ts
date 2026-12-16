import { Spacing2, Spacing5 } from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const chooseMcpToolsStepStyles: Record<string, SxProps<Theme>> = {
  root: {
    display: "grid",
    gap: Spacing5,
    inlineSize: "100%",
    maxInlineSize: "70rem",
    minInlineSize: 0,
  },
  table: {
    display: "grid",
    gap: Spacing2,
    maxInlineSize: "100%",
    minInlineSize: 0,
    "& .MuiTableContainer-root": {
      maxInlineSize: "100%",
      overflowX: "auto",
    },
    "& .lite-paragraph": {
      color: "#6E6E6E",
      marginBlock: 0,
    },
  },
};
