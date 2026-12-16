import { SxProps, Theme } from "@mui/material";
import {
  BorderRadiusMain,
  FocusOutlineColorPrimary,
  FocusOutlineOffsetMain,
  FocusOutlineStyle,
  FocusOutlineWidthMain,
  HueBlue100,
  HueBlue800,
  HueNeutral900,
  HueNeutralWhite,
  Spacing2,
  Spacing3,
  TypographyColorSubordinate,
  TypographyLineHeightBody,
  TypographyLineHeightUi,
  TypographySizeBody,
  TypographySizeSubordinate,
  TypographyWeightBody,
} from "@okta/odyssey-design-tokens";

// Matches the Figma "Responding agent" pill exactly: asymmetric vertical
// padding (7px top / 8px bottom) keeps the icon and text optically centred,
// and the 6px gap doesn't map to an existing spacing token at this size.
const PILL_PADDING_BLOCK_START = "7px";
const PILL_PADDING_BLOCK_END = "8px";
const PILL_PADDING_INLINE = "12px";
const ICON_LABEL_GAP = "6px";

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: "inline-flex",
    alignItems: "center",
    gap: Spacing2,
    maxInlineSize: "100%",
    minInlineSize: 0,
    "& .routed-skill-tooltip-trigger": {
      display: "inline-flex",
      maxInlineSize: "100%",
      minInlineSize: 0,
    },
    "& .routed-skill-tooltip-trigger:focus-visible": {
      outlineColor: FocusOutlineColorPrimary,
      outlineOffset: FocusOutlineOffsetMain,
      outlineStyle: FocusOutlineStyle,
      outlineWidth: FocusOutlineWidthMain,
    },
  },
  caption: {
    fontSize: TypographySizeSubordinate,
    lineHeight: TypographyLineHeightBody,
    color: TypographyColorSubordinate,
    whiteSpace: "nowrap",
  },
  pill: {
    display: "inline-flex",
    maxInlineSize: "min(100%, 36rem)",
    minInlineSize: 0,
    alignItems: "center",
    justifyContent: "center",
    gap: ICON_LABEL_GAP,
    paddingBlockStart: PILL_PADDING_BLOCK_START,
    paddingBlockEnd: PILL_PADDING_BLOCK_END,
    paddingInline: PILL_PADDING_INLINE,
    borderRadius: "100px",
    backgroundColor: HueBlue100,
  },
  icon: {
    display: "flex",
    flexShrink: 0,
    color: "#3F59E4",
  },
  label: {
    display: "block",
    minInlineSize: 0,
    overflow: "hidden",
    textOverflow: "ellipsis",
    fontSize: TypographySizeBody,
    fontWeight: TypographyWeightBody,
    lineHeight: TypographyLineHeightUi,
    color: HueBlue800,
    whiteSpace: "nowrap",
  },
  tooltipList: {
    display: "flex",
    flexDirection: "column",
    gap: Spacing2,
  },
  tooltip: {
    backgroundColor: HueNeutral900,
    borderRadius: BorderRadiusMain,
    color: HueNeutralWhite,
    fontSize: TypographySizeBody,
    lineHeight: TypographyLineHeightBody,
    maxInlineSize: "24rem",
    padding: Spacing3,
  },
};
