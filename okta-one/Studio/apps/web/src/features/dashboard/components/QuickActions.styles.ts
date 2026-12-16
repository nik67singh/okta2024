import { styled, type SxProps, type Theme } from "@mui/material";
import {
  Spacing2,
  Spacing3,
  Spacing4,
  Spacing6,
} from "@okta/odyssey-design-tokens";

export const QuickActionIcon = styled("img")({
  blockSize: "3rem",
  flex: "0 0 auto",
  inlineSize: "3rem",
  insetBlockStart: 0,
  insetInlineEnd: 0,
  objectFit: "contain",
  position: "absolute",
});

export const quickActionsStyles = {
  cardContent: {
    alignItems: "flex-start",
    display: "flex",
    position: "relative",
    transform: "translateY(-8px)",
    width: "100%",
  },
  cardText: {
    display: "flex",
    flexDirection: "column",
    gap: Spacing2,
    minWidth: 0,
    width: "100%",
    "& > *": {
      marginBlock: 0,
    },
    "& h4": {
      color: "#272727",
      fontFamily: "Inter, sans-serif",
      fontSize: "24px",
      fontVariationSettings: '"slnt" 0',
      fontWeight: 400,
      letterSpacing: "-0.15px",
      lineHeight: "30px",
      "& > span": {
        display: "block",
        whiteSpace: "nowrap",
      },
    },
    "& p.MuiTypography-root": {
      color: "#6E6E6E",
      fontFamily: "Inter, sans-serif",
      fontSize: "14px",
      fontWeight: 400,
      letterSpacing: "-0.15px",
      lineHeight: "20px",
      whiteSpace: "nowrap",
    },
  },
  grid: {
    display: "grid",
    gap: Spacing4,
    gridTemplateColumns: "minmax(0, 1fr)",
    "@container (min-width: 42rem)": {
      gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
    },
    "@container (min-width: 75rem)": {
      gridTemplateColumns: "repeat(4, minmax(0, 1fr))",
    },
    "& > .MuiCard-root": {
      blockSize: "186px",
      borderRadius: "16px",
      margin: 0,
    },
    "& .MuiCardActionArea-root": {
      blockSize: "100%",
    },
    "& .MuiCardContent-root": {
      alignItems: "center",
      boxSizing: "border-box",
      display: "flex",
      minBlockSize: "100%",
    },
  },
  page: {
    boxSizing: "border-box",
    display: "flex",
    flexDirection: "column",
    gap: Spacing4,
    marginInline: "auto",
    maxInlineSize: "100%",
    minInlineSize: 0,
    padding: {
      xs: Spacing4,
      md: `${Spacing6} calc(${Spacing6} + ${Spacing6})`,
    },
    width: "100%",
  },
  section: {
    containerType: "inline-size",
    display: "flex",
    flexDirection: "column",
    gap: Spacing3,
    "& > h3": {
      color: "#1D1D21",
      fontFamily: "Aeonik, sans-serif",
      fontSize: "22px",
      fontWeight: 500,
      letterSpacing: "0.02em",
      lineHeight: "125%",
      margin: 0,
    },
  },
} satisfies Record<string, SxProps<Theme>>;
