import { Spacing2, Spacing5 } from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const chooseDataCollectionsStepStyles: Record<string, SxProps<Theme>> = {
  root: {
    display: "grid",
    gap: Spacing5,
    inlineSize: "100%",
    maxInlineSize: "70rem",
  },
  table: {
    display: "grid",
    gap: Spacing2,
    "& .lite-paragraph": {
      color: "#6E6E6E",
      marginBlock: 0,
    },
  },
  selectionCell: {
    alignItems: "center",
    display: "flex",
    justifyContent: "center",
    minInlineSize: 0,
    "& .MuiFormControlLabel-root": {
      margin: 0,
    },
    "& .MuiFormControlLabel-label": {
      blockSize: 1,
      clip: "rect(0 0 0 0)",
      clipPath: "inset(50%)",
      inlineSize: 1,
      overflow: "hidden",
      position: "absolute",
      whiteSpace: "nowrap",
    },
  },
  detailPanel: {
    borderTop: "1px solid",
    borderColor: "divider",
    padding: 3,
  },
  detailSource: {
    alignItems: "center",
    display: "flex",
    gap: 2,
    justifyContent: "space-between",
    maxInlineSize: "32rem",
    paddingBlock: 1,
  },
  detailSources: {
    display: "grid",
    gap: 1,
  },
};
