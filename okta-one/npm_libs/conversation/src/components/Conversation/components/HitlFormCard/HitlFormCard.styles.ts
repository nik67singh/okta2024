import { SxProps, Theme } from "@mui/material";
import {
  BorderColorDisplay,
  BorderRadiusOuter,
  BorderStyleMain,
  BorderWidthMain,
  HueNeutral200,
  HueNeutralWhite,
  PalettePrimaryDark,
  PalettePrimaryMain,
  Spacing0,
  Spacing1,
  Spacing2,
  Spacing3,
  Spacing4,
  Spacing5,
  TypographyWeightBody,
} from "@okta/odyssey-design-tokens";
import { OktaOnePurpleLight } from "../../../../tokens";

const resetTextMargins = {
  "& h1, & h2, & h3, & h4, & h5, & h6, & p": {
    marginBlock: 0,
  },
};

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    width: "100%",
    maxWidth: "64rem",
    display: "flex",
    flexDirection: "column",
    marginBlock: Spacing4,
    gap: Spacing3,
    ...resetTextMargins,
  },
  // Input form styling: white card with shadow and padding
  panel: {
    display: "flex",
    flexDirection: "column",
    padding: Spacing5,
    borderRadius: BorderRadiusOuter,
    boxShadow: "0 2px 6px rgba(0, 0, 0, 0.08),0 8px 24px rgba(0, 0, 0, 0.10)",
    backgroundColor: "background.paper",
  },
  description: {
    marginBlock: Spacing2,
  },
  // Approval card styling: lavender outer frame with white inner card
  approvalWrapper: {
    display: "flex",
    flexDirection: "column",
    padding: Spacing3,
    borderRadius: BorderRadiusOuter,
    boxShadow: "0 2px 6px rgba(0, 0, 0, 0.08),0 8px 24px rgba(0, 0, 0, 0.10)",
    backgroundColor: OktaOnePurpleLight,
  },
  approvalInnerCard: {
    display: "flex",
    flexDirection: "column",
    gap: Spacing5,
    padding: Spacing5,
    borderRadius: BorderRadiusOuter,
    backgroundColor: "background.paper",
  },
  row: {
    display: "flex",
    flexDirection: "column",
    alignItems: "stretch",
    gap: Spacing1,
  },
  fields: {
    display: "flex",
    flexDirection: "column",
    gap: Spacing4,
    width: "100%",
  },
  fieldsetWrapper: {
    width: "100%",
  },
  value: {
    minWidth: 0,
  },
  formControl: {
    width: "100%",
    "& label, & legend, & .MuiFormLabel-root, & .MuiInputLabel-root, & .MuiFormControlLabel-label":
      {
        fontWeight: `${TypographyWeightBody} !important`,
      },
    "& .MuiFormControl-root": {
      width: "100%",
      maxWidth: "100%",
    },
    "& .MuiInputBase-root": {
      width: "100% !important",
      maxWidth: "100% !important",
    },
  },
  switchControl: {
    "& > .MuiBox-root": {
      marginBlockEnd: 0,
    },
    "& > .MuiBox-root > div": {
      justifyContent: "flex-start",
      alignItems: "center",
      gap: Spacing3,
      maxWidth: "none",
    },
  },
  divider: {
    borderBottom: `${BorderWidthMain} ${BorderStyleMain} ${BorderColorDisplay}`,
  },
  // `flexWrap` here (rather than shrinking buttons) is what keeps this from
  // overflowing the sheet's fixed width (see Chat.tsx's `bottomSheetPanel`).
  actionsBetween: {
    display: "flex",
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "flex-start",
    gap: Spacing3,
  },
  commentBox: {
    display: "flex",
    flexDirection: "column",
    gap: Spacing2,
  },
  linkButtonRow: {
    display: "flex",
    flexDirection: "row",
    gap: Spacing0,
  },
  actionBar: {
    width: "100%",
  },
  actionBarCaption: {
    textAlign: "left",
    width: "100%",
  },
  actionBarActions: {
    display: "flex",
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "flex-end",
    alignItems: "center",
    marginInlineStart: "auto",
    gap: Spacing3,
    width: "100%",
    "& > div > button": {
      minWidth: "10rem",
    },
  },
  primaryAction: {
    "& > button": {
      backgroundColor: PalettePrimaryMain,
      borderColor: "transparent",
      color: HueNeutralWhite,
    },
    '& > button:hover:not([aria-disabled="true"])': {
      backgroundColor: PalettePrimaryDark,
    },
  },
  borderlessAction: {
    "& > button": {
      backgroundColor: "transparent",
      border: 0,
    },
    '& > button:hover:not([aria-disabled="true"])': {
      backgroundColor: HueNeutral200,
    },
  },
  approvalRoot: {
    width: "100%",
    maxWidth: "64rem",
    display: "flex",
    flexDirection: "column",
    marginBlock: Spacing3,
    gap: Spacing3,
    ...resetTextMargins,
    padding: Spacing3,
    borderRadius: BorderRadiusOuter,
    boxShadow: "0 2px 6px rgba(0, 0, 0, 0.08),0 8px 24px rgba(0, 0, 0, 0.10)",
    backgroundColor: OktaOnePurpleLight,
  },
};
