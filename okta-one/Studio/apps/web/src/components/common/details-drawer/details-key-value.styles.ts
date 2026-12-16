import type { SxProps, Theme } from "@mui/material";
import {
  Spacing2,
  Spacing4,
  TypographyLineHeightBody,
  TypographyColorSubordinate,
  TypographySizeBody,
  TypographySizeSubordinate,
  TypographyWeightBodyBold,
} from "@okta/odyssey-design-tokens";

export const detailsKeyValueStyles = {
  fullSpanItem: {
    gridColumn: "1 / -1",
  },
  grid: {
    display: "grid",
    columnGap: Spacing4,
    rowGap: Spacing4,
    gridTemplateColumns: {
      sm: "repeat(2, minmax(0, 1fr))",
      xs: "1fr",
    },
    m: 0,
    minInlineSize: 0,
    p: 0,
    width: "100%",
  },
  item: {
    alignContent: "start",
    display: "grid",
    gap: Spacing2,
    gridTemplateRows: "auto auto",
    minInlineSize: 0,
  },
  label: {
    color: TypographyColorSubordinate,
    fontSize: TypographySizeSubordinate,
    fontWeight: TypographyWeightBodyBold,
    lineHeight: 1.3,
    letterSpacing: "0.02em",
    minInlineSize: 0,
    textTransform: "uppercase",
  },
  textValue: {
    color: "text.primary",
    display: "block",
    fontSize: TypographySizeBody,
    lineHeight: TypographyLineHeightBody,
    m: 0,
    minInlineSize: 0,
    overflowWrap: "anywhere",
    wordBreak: "break-word",
  },
  value: {
    m: 0,
    minInlineSize: 0,
    overflowWrap: "anywhere",
    wordBreak: "break-word",
    "& p, & ul, & ol": {
      m: 0,
    },
  },
} satisfies Record<string, SxProps<Theme>>;
