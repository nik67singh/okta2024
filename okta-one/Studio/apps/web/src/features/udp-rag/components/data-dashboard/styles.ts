import type { SxProps, Theme } from "@mui/material";
import {
  Spacing0,
  Spacing1,
  Spacing2,
  Spacing3,
  Spacing4,
} from "@okta/odyssey-design-tokens";

export const ragDashboardStyles = {
  connectorValuesList: {
    display: "grid",
    gap: 1,
    m: 0,
    p: 0,
  },
  connectorValuesListItem: {
    display: "grid",
    gap: Spacing1,
    minInlineSize: 0,
  },
  drawerSections: {
    display: "grid",
    gap: Spacing2,
    // Same spacing as the key-value grid's row gap, so the data sources
    // section sits one field-gap below "Last updated".
    marginBlockStart: Spacing4,
    minInlineSize: 0,
    // Each list row already pads itself, so drop the accordion body's own
    // vertical padding to avoid a double gap under the heading.
    "& .MuiAccordionDetails-root": { paddingBlock: Spacing0 },
  },
  dataSourceAccordions: {
    display: "grid",
    minInlineSize: 0,
    // The section's rule above removes the accordion body's vertical padding for
    // its direct body; the nested accordions need theirs back, or their fields
    // sit against the divider lines.
    "& .MuiAccordionDetails-root": { paddingBlock: Spacing3 },
  },
  dataSourceDetails: { minInlineSize: 0 },
  pillList: {
    display: "flex",
    flexWrap: "wrap",
    gap: 1,
    m: 0,
    p: 0,
  },
  pillListItem: {
    backgroundColor: "grey.100",
    borderRadius: 1,
    display: "block",
    maxInlineSize: "100%",
    overflowWrap: "anywhere",
    px: 1,
    py: 1,
  },
} satisfies Record<string, SxProps<Theme>>;
