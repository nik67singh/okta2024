import { Spacing4, Spacing6 } from "@okta/odyssey-design-tokens";
import type { SxProps, Theme } from "@mui/material";

export const collectionFormStyles: Record<string, SxProps<Theme>> = {
  // minmax(0, 1fr) lets a wide child (the data sources table) shrink to the
  // page width so it scrolls inside its own container, instead of widening the
  // grid and making the whole page scroll sideways.
  sections: {
    display: "grid",
    gap: Spacing6,
    gridTemplateColumns: "minmax(0, 1fr)",
    inlineSize: "100%",
  },
  // The notice sits above the setup fields with a gap between them.
  setupGroup: { display: "grid", gap: Spacing4, inlineSize: "100%" },
};
