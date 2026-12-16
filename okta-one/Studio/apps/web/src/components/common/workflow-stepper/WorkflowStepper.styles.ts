import type { SxProps, Theme } from "@mui/material";
import {
  BorderRadiusMain,
  HueNeutral50,
  HueNeutralWhite,
  Spacing1,
  Spacing3,
  Spacing4,
  Spacing5,
  Spacing6,
  Spacing7,
} from "@okta/odyssey-design-tokens";

export const workflowStepperStyles = {
  page: {
    backgroundColor: HueNeutral50,
    blockSize: "100dvh",
    display: "grid",
    gridTemplateRows: "auto minmax(0, 1fr)",
    overflow: "hidden",
  },
  // Odyssey banner guidance: inset from the page edges and spaced below the
  // header rather than stretched edge to edge. Stacked notices share one gap.
  notice: {
    display: "grid",
    gap: Spacing3,
    paddingBlockStart: Spacing4,
    paddingInlineEnd: Spacing6,
    paddingInlineStart: Spacing7,
  },
  header: {
    paddingBlockEnd: Spacing1,
    paddingBlockStart: Spacing4,
    paddingInlineEnd: Spacing6,
    paddingInlineStart: Spacing7,
  },
  headerBackLink: {
    marginBlockEnd: Spacing4,
  },
  headerDescription: {
    marginBlockStart: Spacing1,
  },
  root: {
    columnGap: Spacing6,
    display: "grid",
    gridTemplateColumns: "minmax(18rem, 20rem) minmax(0, 1fr)",
    gridTemplateRows: "minmax(0, 1fr) auto",
    minBlockSize: 0,
    blockSize: "auto",
    paddingBlockEnd: Spacing5,
    paddingBlockStart: Spacing5,
    paddingInlineEnd: Spacing6,
    paddingInlineStart: Spacing7,
    rowGap: Spacing3,
    "@media (max-width: 56rem)": {
      gridTemplateColumns: "1fr",
      gridTemplateRows: "auto auto auto",
    },
  },
  sidebar: {
    gridRow: "1 / span 2",
    minInlineSize: 0,
    "@media (max-width: 56rem)": { gridRow: "auto" },
  },
  content: {
    backgroundColor: HueNeutralWhite,
    borderRadius: BorderRadiusMain,
    minBlockSize: 0,
    overflow: "hidden",
  },
  body: {
    blockSize: "100%",
    minBlockSize: 0,
    overflow: "auto",
    padding: Spacing5,
  },
  footer: {
    backgroundColor: HueNeutral50,
    display: "flex",
    justifyContent: "flex-end",
    minBlockSize: "fit-content",
    paddingBlock: Spacing4,
    position: "sticky",
    insetBlockEnd: 0,
    zIndex: 1,
  },
} satisfies Record<string, SxProps<Theme>>;
