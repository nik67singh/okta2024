import {
  BorderRadiusMain,
  HueNeutral100,
  HueNeutralWhite,
  Spacing3,
  Spacing5,
  BorderColorDisplay,
} from "@okta/odyssey-design-tokens";

export const loadingSkeletonStyles = {
  root: { display: "grid", gap: Spacing3, width: "100%", minWidth: 0 },
  table: {
    display: "grid",
    gap: Spacing3,
    padding: Spacing5,
    backgroundColor: HueNeutralWhite,
    minWidth: 0,
  },
  tableRow: {
    display: "grid",
    gap: Spacing3,
    paddingBlock: Spacing3,
    borderBottom: `1px solid ${BorderColorDisplay}`,
    minWidth: 0,
  },
  bone: {
    backgroundColor: HueNeutral100,
    borderRadius: BorderRadiusMain,
    "&::after": {
      background: `linear-gradient(90deg, transparent, ${HueNeutralWhite}, transparent)`,
    },
    "@media (prefers-reduced-motion: reduce)": {
      animation: "none",
      "&::after": { animation: "none", display: "none" },
    },
  },
};
