import {
  BorderColorDisplay,
  HueNeutralWhite,
  Spacing3,
  Spacing4,
  Spacing5,
} from "@okta/odyssey-design-tokens";

export const previewStyles = {
  notice: { "&& .MuiAlert-root": { marginBottom: Spacing5 } },
  metrics: {
    display: "grid",
    gridTemplateColumns: { xs: "1fr 1fr", md: "repeat(4, minmax(0, 1fr))" },
    gap: Spacing4,
    marginBottom: Spacing5,
  },
  metric: {
    backgroundColor: HueNeutralWhite,
    padding: Spacing5,
    minWidth: 0,
    "& p": { margin: 0 },
    "& p + p": { marginTop: Spacing3 },
  },
  performance: {
    backgroundColor: HueNeutralWhite,
    padding: Spacing5,
    "& .MuiTabs-root": { marginBottom: Spacing4 },
  },
  table: {
    overflowX: "auto",
    "& table": { width: "100%", borderCollapse: "collapse" },
    "& th, & td": {
      textAlign: "left",
      padding: Spacing4,
      borderBottom: `1px solid ${BorderColorDisplay}`,
    },
  },
};
