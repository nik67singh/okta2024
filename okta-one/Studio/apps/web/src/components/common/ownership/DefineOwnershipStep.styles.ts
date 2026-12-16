import { Spacing1, Spacing2, Spacing3 } from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const defineOwnershipStepStyles: Record<string, SxProps<Theme>> = {
  description: { color: "text.secondary" },
  dialogContent: {
    display: "grid",
    alignContent: "start",
    gap: Spacing2,
    inlineSize: "min(32rem, 80vw)",
    maxInlineSize: "100%",
    // Keep the input focus ring inside the dialog's scrollable content bounds.
    paddingBlockEnd: Spacing1,
    "& .MuiChip-root": {
      maxInlineSize: "100%",
    },
  },
  header: {
    display: "grid",
    gap: Spacing1,
  },
  tableActions: {
    alignItems: "center",
    display: "flex",
    gap: Spacing2,
  },
  sectionHeader: {
    display: "grid",
    gap: Spacing1,
    minInlineSize: 0,
  },
  // Add/Remove sit top right beside the Owners heading (Figma), wrapping under
  // it on narrow widths.
  sectionHeaderRow: {
    alignItems: "flex-start",
    display: "flex",
    flexWrap: "wrap",
    gap: Spacing3,
    justifyContent: "space-between",
  },
  root: {
    display: "grid",
    gap: Spacing3,
    inlineSize: "100%",
    maxInlineSize: "70rem",
  },
};
