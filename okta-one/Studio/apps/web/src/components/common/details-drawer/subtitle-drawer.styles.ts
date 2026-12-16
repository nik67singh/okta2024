import {
  Spacing2,
  Spacing4,
  Spacing5,
  HueNeutral200,
  TypographyColorSubordinate,
} from "@okta/odyssey-design-tokens";

export const subtitleDrawerStyles = {
  frame: {
    display: "flex",
    flexDirection: "column",
    height: "100%",
    minHeight: 0,
  },
  header: {
    display: "flex",
    alignItems: "flex-start",
    gap: Spacing2,
    padding: `${Spacing4} ${Spacing5}`,
    flexShrink: 0,
  },
  heading: { flex: 1, minWidth: 0, overflowWrap: "anywhere" },
  titleText: {
    minWidth: 0,
    flex: "0 1 auto",
    "& h5, & span": {
      display: "block",
      overflow: "hidden",
      textOverflow: "ellipsis",
      whiteSpace: "nowrap",
    },
  },
  titleRow: {
    alignItems: "center",
    display: "flex",
    flexWrap: "nowrap",
    gap: Spacing2,
    minWidth: 0,
  },
  subtitle: {
    marginTop: Spacing2,
    "& p": { color: TypographyColorSubordinate, margin: 0 },
  },
  headerDivider: { borderBottom: `1px solid ${HueNeutral200}` },
  body: { padding: Spacing5, overflowY: "auto", flex: 1, minHeight: 0 },
  footer: {
    display: "flex",
    justifyContent: "flex-end",
    flexWrap: "wrap",
    gap: Spacing2,
    padding: `${Spacing4} ${Spacing5}`,
    flexShrink: 0,
  },
  footerDivider: { borderTop: `1px solid ${HueNeutral200}` },
} as const;
