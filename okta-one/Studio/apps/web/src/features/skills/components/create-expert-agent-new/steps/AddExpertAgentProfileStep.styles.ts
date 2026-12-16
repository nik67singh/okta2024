import {
  Spacing0,
  Spacing1,
  Spacing2,
  Spacing3,
  Spacing4,
  TypographyColorSubordinate,
  TypographyLineHeightBody,
  TypographySizeBody,
} from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const addExpertAgentProfileStepStyles: Record<string, SxProps<Theme>> = {
  nameField: {
    display: "grid",
    gap: Spacing1,
    inlineSize: "100%",
    "& > .MuiFormControl-root": { marginBlockEnd: Spacing0 },
  },
  nameAvailability: {
    display: "flex",
    alignItems: "center",
    gap: Spacing2,
    margin: Spacing0,
    color: TypographyColorSubordinate,
    fontSize: TypographySizeBody,
    lineHeight: TypographyLineHeightBody,
    "& > span:first-of-type": { display: "inline-flex", flexShrink: 0 },
    "& .MuiCircularProgress-root": {
      maxInlineSize: Spacing4,
      maxBlockSize: Spacing4,
    },
  },
  fieldWithHint: { display: "grid", gap: Spacing1, inlineSize: "100%" },
  fields: { display: "grid", gap: Spacing3, inlineSize: "100%" },
  formLayout: {
    inlineSize: "80%",
    "& .lite-paragraph": {
      color: "#6B7280",
      marginBlockEnd: Spacing3,
      marginBlockStart: Spacing1,
    },
    "& .character-count": {
      color: "#6B7280",
      fontSize: "0.875rem",
      lineHeight: 0.2,
      textAlign: "end",
    },
    '& [data-se="expert-agent-description-guidance-tooltip"]': {
      alignItems: "center",
      display: "inline-flex",
      verticalAlign: "middle",
      "& svg": {
        display: "block",
      },
    },
    "& form": {
      inlineSize: "100%",
      maxInlineSize: "none",
      maxWidth: "none",
    },
    "& fieldset": {
      inlineSize: "100%",
      maxInlineSize: "none",
      maxWidth: "none",
    },
  },
  systemInstructionField: {
    inlineSize: "100%",
    marginBlockStart: Spacing3,
  },
};
