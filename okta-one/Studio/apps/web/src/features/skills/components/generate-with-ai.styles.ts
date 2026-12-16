import type { SxProps, Theme } from "@mui/material";
import {
  Spacing1,
  TypographyColorSubordinate,
  TypographySizeBody,
} from "@okta/odyssey-design-tokens";

export const generateWithAiRowStyles = {
  alignItems: "center",
  display: "flex",
  gap: Spacing1,
  '& [role="img"]': {
    color: TypographyColorSubordinate,
  },
  "& > a, & > span": {
    alignItems: "center",
    display: "inline-flex",
  },
} satisfies SxProps<Theme>;

export const generateWithAiIconStyles = {
  display: "flex",
  alignItems: "center",
  flexShrink: 0,
  inlineSize: TypographySizeBody,
  blockSize: TypographySizeBody,
  "& svg": {
    display: "block",
    inlineSize: "100%",
    blockSize: "100%",
    fill: "currentColor",
    strokeWidth: 0,
  },
} satisfies SxProps<Theme>;
