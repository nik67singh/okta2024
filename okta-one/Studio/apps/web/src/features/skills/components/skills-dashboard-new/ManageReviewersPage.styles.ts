import type { SxProps, Theme } from "@mui/material";
import { alpha } from "@mui/material/styles";
import { HueNeutralWhite, Spacing2 } from "@okta/odyssey-design-tokens";

export const manageReviewersStyles = {
  addDialogContent: {
    alignContent: "start",
    display: "grid",
    gap: Spacing2,
    inlineSize: "min(32rem, 80vw)",
    maxInlineSize: "100%",
    paddingBlockEnd: Spacing2,
    "& .MuiChip-root": {
      maxInlineSize: "100%",
    },
  },
  pageLoader: {
    alignItems: "center",
    backgroundColor: alpha(HueNeutralWhite, 0.9),
    display: "flex",
    justifyContent: "center",
    zIndex: (theme: Theme) => theme.zIndex.modal + 1,
  },
} satisfies Record<string, SxProps<Theme>>;
