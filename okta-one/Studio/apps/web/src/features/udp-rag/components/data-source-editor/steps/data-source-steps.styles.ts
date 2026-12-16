import {
  Spacing1,
  Spacing2,
  Spacing3,
  Spacing5,
  TypographyColorHeading,
  TypographyFamilyBody,
  TypographyLineHeightUi,
  TypographySizeBody,
  TypographyWeightBodyBold,
} from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const dataSourceStepStyles: Record<string, SxProps<Theme>> = {
  // Shared step stack for the define, ownership, and access steps.
  stack: {
    display: "grid",
    gap: Spacing3,
    inlineSize: "100%",
    maxInlineSize: "42rem",
    paddingBlockStart: Spacing5,
  },
  // The source step is one grid. The Select's own 16px bottom margin is the
  // Select-to-connector distance in the Figma, so the grid adds no row gap.
  sourceStack: {
    display: "grid",
    gap: 0,
    inlineSize: "100%",
    maxInlineSize: "42rem",
  },
  // Connector block: header, then fields, spaced 14px apart (Figma).
  connectorBlock: {
    display: "grid",
    gap: Spacing3,
  },
  // Connector title row and its hint read as one header; the hint sits 4px under
  // the title (Figma).
  connectorHeader: {
    display: "grid",
    gap: Spacing1,
  },
  // Details drawer: each connector fact is its own block, spaced apart so the
  // label/value/description groups read as separate entries.
  section: {
    display: "grid",
    gap: Spacing5,
  },
  sectionItem: {
    display: "grid",
    gap: Spacing1,
  },
  // Connector heading row: the title and the Details link share one line.
  inlineAction: {
    alignItems: "flex-end",
    display: "flex",
    gap: Spacing2,
  },
  // Figma: Labels/Body/Bold, used for the connector title and the Details
  // drawer's fact labels. Odyssey's Typography has no weight prop, so the rule
  // sets the token values on the text element.
  connectorTitle: {
    "& *": {
      color: TypographyColorHeading,
      fontFamily: TypographyFamilyBody,
      fontSize: TypographySizeBody,
      fontWeight: TypographyWeightBodyBold,
      lineHeight: TypographyLineHeightUi,
    },
  },
};
