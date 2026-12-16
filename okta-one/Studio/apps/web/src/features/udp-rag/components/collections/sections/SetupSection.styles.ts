import { Spacing1, Spacing5 } from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const setupSectionStyles: Record<string, SxProps<Theme>> = {
  fields: { display: "grid", gap: Spacing5, inlineSize: "100%" },
  formLayout: {
    inlineSize: "70%",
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
  nameField: { display: "grid", gap: Spacing1, inlineSize: "100%" },
};
