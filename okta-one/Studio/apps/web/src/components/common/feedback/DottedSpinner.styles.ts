import { TypographyColorSubordinate } from "@okta/odyssey-design-tokens";

export const dottedSpinnerStyles = {
  root: {
    display: "inline-block",
    position: "relative",
    width: "20px",
    height: "20px",
    flexShrink: 0,
    verticalAlign: "middle",
    color: TypographyColorSubordinate,
    "@keyframes spinner-dot-fade": {
      "0%, 100%": { opacity: 1 },
      "75%": { opacity: 0.2 },
    },
  },
  dot: {
    position: "absolute",
    top: "8px",
    left: "8px",
    width: "4px",
    height: "4px",
    borderRadius: "50%",
    backgroundColor: "currentColor",
    animation: "spinner-dot-fade 1s linear infinite",
    "@media (prefers-reduced-motion: reduce)": { animation: "none" },
  },
};
