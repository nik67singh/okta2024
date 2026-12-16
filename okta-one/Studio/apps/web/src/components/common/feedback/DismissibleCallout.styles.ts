import {
  FocusOutlineColorPrimary,
  FocusOutlineOffsetMain,
  FocusOutlineStyle,
  FocusOutlineWidthMain,
  Spacing1,
  Spacing3,
  Spacing5,
} from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const dismissibleCalloutStyles: Record<string, SxProps<Theme>> = {
  closeButton: {
    alignItems: "center",
    appearance: "none",
    backgroundColor: "transparent",
    border: 0,
    color: "inherit",
    cursor: "pointer",
    display: "inline-flex",
    insetBlockStart: Spacing3,
    insetInlineEnd: Spacing5,
    justifyContent: "center",
    lineHeight: 0,
    margin: 0,
    padding: Spacing1,
    position: "absolute",
  },
  closeIcon: {
    cursor: "pointer",
    pointerEvents: "none",
  },
  closeButtonFocus: {
    outlineColor: FocusOutlineColorPrimary,
    outlineOffset: FocusOutlineOffsetMain,
    outlineStyle: FocusOutlineStyle,
    outlineWidth: FocusOutlineWidthMain,
  },
  root: {
    position: "relative",
    "& [role='alert'], & [role='status']": {
      paddingInlineEnd: "calc(" + Spacing5 + " * 2)",
    },
  },
  rootStatic: {
    position: "relative",
  },
};
