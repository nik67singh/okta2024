import { Spacing2 } from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const chipListInputStyles: Record<string, SxProps<Theme>> = {
  section: {
    display: "grid",
    gap: Spacing2,
    marginBlockEnd: "1rem",
  },
  // The text box and buttons share one row under the field's label row, so the
  // buttons line up with the box without measuring the label height.
  inlineAction: {
    alignItems: "center",
    display: "flex",
    gap: Spacing2,
  },
  actions: {
    alignItems: "flex-start",
    display: "flex",
    gap: Spacing2,
  },
  chipField: {
    flex: 1,
    minWidth: 0,
  },
  tagRow: {
    display: "flex",
    flexWrap: "wrap",
    gap: Spacing2,
  },
};
