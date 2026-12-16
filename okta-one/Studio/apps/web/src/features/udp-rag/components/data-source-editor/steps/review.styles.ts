import {
  BorderStyleMain,
  BorderWidthMain,
  Spacing2,
  Spacing3,
  Spacing5,
} from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

// The label column is fixed so every value starts at the same x-position in a
// section. The width matches the longest review label in the design.
const REVIEW_LABEL_COLUMN = "10.7rem";

// The review card spans the full step width so its dividers reach the card edge.
export const reviewStyles: Record<string, SxProps<Theme>> = {
  reviewRoot: {
    display: "grid",
    gap: Spacing3,
    inlineSize: "100%",
    paddingBlockStart: Spacing5,
  },
  reviewSection: {
    borderBlockEnd: `${BorderWidthMain} ${BorderStyleMain}`,
    borderColor: "divider",
    display: "grid",
    gap: Spacing2,
    paddingBlockEnd: Spacing3,
  },
  // Each row stacks its label beside its value. Long values wrap inside the value
  // column, so URL lists stay inside their cell.
  reviewGrid: {
    display: "grid",
    gridTemplateColumns: "minmax(0, 1fr)",
    rowGap: Spacing2,
  },
  reviewRow: {
    alignItems: "baseline",
    columnGap: Spacing3,
    display: "grid",
    gridTemplateColumns: `${REVIEW_LABEL_COLUMN} minmax(0, 1fr)`,
    minWidth: 0,
    overflowWrap: "anywhere",
  },
};
