import {
  Spacing1,
  Spacing2,
  TypographyColorSubordinate,
  TypographyLineHeightBody,
  TypographySizeSubordinate,
} from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const searchableMultiSelectStyles: Record<string, SxProps<Theme>> = {
  // Checkbox, then the label with its optional description underneath. Rows
  // stay top-aligned so a description wraps under the label, not the checkbox.
  option: {
    alignItems: "flex-start",
    display: "flex",
    gap: Spacing2,
  },
  // Centres the checkbox on the label's first line, which matches Odyssey's
  // multi-select menu: the box is TypographyLineHeightUi (1.2em) tall and the
  // label line is TypographyLineHeightBody (1.5em), so it drops by half the
  // 0.3em difference. The option row owns selection; the box only mirrors it.
  checkbox: {
    flexShrink: 0,
    marginBlockStart: "0.15em",
    pointerEvents: "none",
  },
  optionText: {
    display: "grid",
    gap: Spacing1,
    lineHeight: TypographyLineHeightBody,
    minInlineSize: 0,
  },
  optionDescription: {
    color: TypographyColorSubordinate,
    fontSize: TypographySizeSubordinate,
    lineHeight: TypographyLineHeightBody,
    // Long values such as URLs have no spaces, so let them wrap anywhere
    // instead of widening the menu.
    overflowWrap: "anywhere",
  },
  createOption: {
    alignItems: "center",
    display: "flex",
    gap: Spacing2,
  },
};
