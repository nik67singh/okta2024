import type { SxProps, Theme } from "@mui/material";
import {
  HueBlue500,
  HueNeutral400,
  HueNeutral50,
  HueNeutralWhite,
} from "@okta/odyssey-design-tokens";

export const sidebarLayoutStyles = {
  root: {
    alignItems: "stretch",
    display: "flex",
    height: "100vh",
    isolation: "isolate",
    minInlineSize: 0,
    overflow: "hidden",
  },
  sideNavRegion: {
    flexShrink: 0,
    height: "100vh",
    position: "sticky",
    top: 0,
    zIndex: (theme) => theme.zIndex.drawer,
    '& [data-se="scrollable-region"]': {
      paddingInline: "1.5rem",
    },
    '& [data-se="tb--sidenav-text-container"]': {
      paddingBlock: "0.875rem",
    },
    '& [data-se="tb--sidenav-text-container"] svg': {
      blockSize: "1.5rem",
      color: HueNeutral400,
      stroke: "currentColor",
      inlineSize: "1.5rem",
    },
    '& [data-se="tb--sidenav-text-container"][aria-current="page"] svg': {
      color: "currentColor",
    },
  },
  mainContent: {
    backgroundColor: HueNeutral50,
    flex: "1 1 auto",
    height: "100vh",
    minInlineSize: 0,
    overflow: "auto",
  },
  footer: {
    inlineSize: "100%",
    "& button": {
      inlineSize: "100%",
      justifyContent: "flex-start",
      minInlineSize: 0,
    },
  },
  // The profile button stays the same menu; only the avatar shows. Its accessible name
  // comes from the button's aria-label, so hiding the name text loses nothing.
  compactFooter: {
    "& button": {
      justifyContent: "center",
      minInlineSize: 0,
      paddingInline: "0.25rem",
    },
    "& button > div > div:first-of-type": { paddingInlineEnd: 0 },
    "& button > div > div:not(:first-of-type)": { display: "none" },
  },
  popover: {
    minWidth: "24rem",
  },
  popoverHeader: {
    mb: 3,
  },
  popoverActions: {
    display: "grid",
    gap: 1,
  },
  logo: {
    alignItems: "center",
    cursor: "pointer",
    display: "flex",
    inlineSize: "100%",
    minInlineSize: 0,
    "& img": {
      blockSize: "auto",
      display: "block",
      inlineSize: "100%",
      maxInlineSize: "18.125rem",
    },
  },
  profileAvatar: {
    alignItems: "center",
    backgroundColor: HueBlue500,
    borderRadius: "999rem",
    color: HueNeutralWhite,
    display: "flex",
    fontSize: "0.75rem",
    fontWeight: 700,
    height: "2rem",
    justifyContent: "center",
    width: "2rem",
  },
} satisfies Record<string, SxProps<Theme>>;
