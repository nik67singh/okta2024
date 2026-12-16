import { Spacing1, Spacing3 } from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const dataSourcesSectionStyles: Record<string, SxProps<Theme>> = {
  description: { color: "text.secondary" },
  root: {
    display: "grid",
    gap: Spacing3,
    gridTemplateColumns: "minmax(0, 1fr)",
    inlineSize: "100%",
    minInlineSize: 0,
  },
  sectionHeader: { display: "grid", gap: Spacing1 },
  table: {
    minInlineSize: 0,
    // DataView always renders a "Select all" / "Select none" bar when row
    // selection is on, and has no prop, class or attribute to target it.
    "& > div > div:has(+ div .MuiTableContainer-root):has(.MuiButton-root):not(:has(input))":
      { display: "none" },
  },
};
