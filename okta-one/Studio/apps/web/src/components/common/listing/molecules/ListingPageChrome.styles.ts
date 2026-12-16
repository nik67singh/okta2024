import {
  Spacing0,
  Spacing4,
  Spacing6,
  TypographyColorSubordinate,
} from "@okta/odyssey-design-tokens";

export const listingPageChromeStyles = {
  breadcrumb: {
    marginBlockEnd: Spacing4,
    marginInline: Spacing6,
    paddingBlockStart: Spacing6,
    paddingInline: Spacing6,
  },
  content: {
    display: "grid",
    // A bare 1fr track has an automatic minimum, so a table wider than the page stretches the
    // track and the whole page scrolls sideways. minmax(0, 1fr) lets the table scroll inside
    // its own container instead.
    gridTemplateColumns: "minmax(0, 1fr)",
    gap: Spacing0,
    width: "100%",
  },
  pageTemplate: {
    "& > div:first-of-type": {
      "@media (max-width: 899px)": {
        marginInline: 0,
        padding: Spacing4,
      },
    },
    "& h4.MuiTypography-root + p.MuiTypography-root": {
      color: TypographyColorSubordinate,
    },
  },
  pageTemplateWithBreadcrumb: {
    "& > div:first-of-type": {
      paddingBlockStart: 0,
    },
  },
  pageTemplateDescriptionNoWrap: {
    "& h4.MuiTypography-root + p.MuiTypography-root": {
      color: TypographyColorSubordinate,
      "@media (min-width: 900px)": {
        whiteSpace: "nowrap",
      },
    },
  },
} as const;
