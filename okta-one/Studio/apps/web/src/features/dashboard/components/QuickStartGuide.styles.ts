import { styled, type SxProps, type Theme } from "@mui/material";
import {
  BorderRadiusRound,
  BorderRadiusOuter,
  HueNeutralWhite,
  Spacing2,
  Spacing4,
  Spacing5,
  Spacing7,
  TypographyFamilyBody,
} from "@okta/odyssey-design-tokens";

export const QuickStartIllustration = styled("img")({
  blockSize: "clamp(4rem, 9vw, 11rem)",
  inlineSize: "clamp(4rem, 9vw, 11rem)",
  objectFit: "contain",
  position: "relative",
  zIndex: 1,
  "@media (max-width: 1199.95px)": {
    blockSize: "7.5rem",
    inlineSize: "7.5rem",
  },
  "@media (max-width: 899.95px)": {
    blockSize: "5rem",
    inlineSize: "5rem",
  },
});

export const QuickStartSparkle = styled("span")({
  backgroundColor: "rgba(255, 255, 255, 0.18)",
  clipPath:
    "polygon(50% 0, 52% 48%, 100% 50%, 52% 52%, 50% 100%, 48% 52%, 0 50%, 48% 48%)",
  pointerEvents: "none",
  position: "absolute",
  zIndex: 0,
});

export const QuickStartSection = styled("section")(({ theme }) => ({
  alignItems: "center",
  backgroundColor: "#27A8B1",
  borderRadius: BorderRadiusOuter,
  blockSize: "auto",
  boxSizing: "border-box",
  display: "grid",
  gap: Spacing2,
  gridTemplateColumns: "minmax(0, 1fr)",
  overflow: "hidden",
  padding: Spacing4,
  position: "relative",
  minBlockSize: "190px",
  "& h2": {
    color: `${HueNeutralWhite} !important`,
    fontFamily: TypographyFamilyBody,
    fontSize: "0.7rem",
    fontWeight: 700,
    letterSpacing: 0,
    lineHeight: 1.25,
    margin: 0,
  },
  "& p": {
    color: `${HueNeutralWhite} !important`,
    fontFamily: TypographyFamilyBody,
    fontSize: "0.875rem",
    fontWeight: 700,
    letterSpacing: "0.16em",
    lineHeight: 1.5,
    marginBlockEnd: Spacing4,
    textTransform: "uppercase",
  },
  [theme.breakpoints.up("md")]: {
    blockSize: "200px",
    "& h2": {
      fontSize: "15px",
    },
  },
  [theme.breakpoints.up("lg")]: {
    blockSize: "220px",
    padding: `${Spacing5} ${Spacing7}`,
    "& h2": {
      fontSize: "19px",
    },
  },
  "@media (min-width: 1350px)": {
    "& h2": {
      fontSize: "20px",
    },
  },
  [theme.breakpoints.up("xl")]: {
    blockSize: "250px",
    "& h2": {
      fontSize: "26px",
    },
  },
  [theme.breakpoints.down("sm")]: {
    gridTemplateColumns: "minmax(0, 1fr)",
    padding: Spacing4,
    "& h2": {
      fontSize: "0.7rem",
    },
  },
}));

export const quickStartGuideStyles = {
  actions: {
    marginBlockStart: Spacing4,
    "& .MuiButton-root": {
      backgroundColor: HueNeutralWhite,
      borderColor: HueNeutralWhite,
      borderRadius: BorderRadiusRound,
      color: "#1A1D23",
      minInlineSize: "10rem",
      "&:hover": {
        backgroundColor: HueNeutralWhite,
        borderColor: HueNeutralWhite,
      },
    },
  },
  content: {
    alignItems: "flex-start",
    display: "flex",
    flexDirection: "column",
    inlineSize: {
      xs: `calc(100% - ${Spacing5} - 5rem)`,
      sm: "100%",
    },
    minWidth: 0,
    position: "relative",
    zIndex: 1,
  },
  headingLine: {
    display: "block",
    whiteSpace: {
      xs: "normal",
      sm: "nowrap",
    },
  },
  illustration: {
    alignItems: "center",
    display: "flex",
    insetBlockStart: "50%",
    insetInlineEnd: {
      xs: Spacing5,
      lg: "clamp(5rem, 5vw, 7rem)",
      xl: "7rem",
    },
    justifyContent: "center",
    minInlineSize: 0,
    position: "absolute",
    transform: "translateY(-50%)",
    zIndex: 1,
    "& [data-sparkle='left']": {
      blockSize: "70%",
      inlineSize: "70%",
      insetBlockStart: "48%",
      insetInlineStart: "-65%",
    },
    "& [data-sparkle='top-right']": {
      blockSize: "32%",
      inlineSize: "32%",
      insetBlockStart: "-8%",
      insetInlineEnd: { xs: "-10%", lg: "-28%" },
    },
    "& [data-sparkle='bottom-right']": {
      blockSize: "70%",
      inlineSize: "70%",
      insetBlockEnd: "-18%",
      insetInlineEnd: { xs: "-20%", lg: "-65%" },
    },
  },
} satisfies Record<string, SxProps<Theme>>;
