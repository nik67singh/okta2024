import { SxProps, Theme } from "@mui/material";
import { Spacing3, Spacing4 } from "@okta/odyssey-design-tokens";

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: "flex",
    flexDirection: "column",
    gap: Spacing4,
    flex: 1,
    inlineSize: "100%",
    // Deliberately no `overflowY: auto` here — this component is only ever
    // rendered inside Chat.tsx's already-scrolling container, so declaring
    // a second one here would just be a redundant, dead scroll context.
  },
  aiTurn: {
    display: "flex",
    flexDirection: "column",
    minInlineSize: 0,
  },
  routedSkillTag: {
    alignSelf: "flex-start",
    marginBlockStart: Spacing3,
    maxInlineSize: "100%",
  },
};
