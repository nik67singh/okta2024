import { SxProps, Theme } from "@mui/material";
import { Spacing3 } from "@okta/odyssey-design-tokens";

const THINKING_DOT_COLOR = "#6366F1";
const THINKING_DOT_COLOR_LIGHT = "rgba(99, 102, 241, 0.55)";
const THINKING_DOT_COLOR_LIGHTER = "rgba(99, 102, 241, 0.25)";

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: "flex",
    alignItems: "center",
    gap: 2,
    padding: Spacing3,
  },
  loader: {
    animation: "thinking-dot-triangle 1s infinite",
    aspectRatio: "1.154",
    background: [
      `radial-gradient(farthest-side, ${THINKING_DOT_COLOR} 90%, transparent) 50% 0`,
      `radial-gradient(farthest-side, ${THINKING_DOT_COLOR_LIGHT} 90%, transparent) 0 100%`,
      `radial-gradient(farthest-side, ${THINKING_DOT_COLOR_LIGHTER} 90%, transparent) 100% 100%`,
    ].join(", "),
    backgroundRepeat: "no-repeat",
    backgroundSize: "30% calc(30% * 1.154)",
    flexShrink: 0,
    inlineSize: "1.25rem",
    "@keyframes thinking-dot-triangle": {
      "50%, 100%": {
        backgroundPosition: "100% 100%, 50% 0, 0 100%",
      },
    },
    "@media (prefers-reduced-motion: reduce)": {
      animation: "none",
    },
  },
};
