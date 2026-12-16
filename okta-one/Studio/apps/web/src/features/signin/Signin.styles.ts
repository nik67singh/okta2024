import { styled, type SxProps, type Theme } from "@mui/material";
import {
  HueNeutral500,
  HueNeutralWhite,
  Spacing2,
  Spacing4,
  Spacing6,
  Spacing7,
} from "@okta/odyssey-design-tokens";

export const SigninBrandImage = styled("img")({
  blockSize: "auto",
  display: "block",
  flexShrink: 0,
  inlineSize: "100%",
});

export const SigninIllustration = styled("img")({
  blockSize: "auto",
  display: "block",
  flexShrink: 0,
  inlineSize: "min(28rem, 60dvh, 82vw)",
  objectFit: "contain",
});

export const signinStyles = {
  action: {
    flexShrink: 0,
    inlineSize: "min(17rem, calc(100vw - 2rem))",
    "& button": {
      minBlockSize: "3.25rem",
    },
  },
  brand: {
    alignItems: "center",
    display: "flex",
    flexDirection: "column",
    flexShrink: 0,
    gap: Spacing2,
    inlineSize: "min(28rem, 76vw)",
    textAlign: "center",
    "& p": {
      color: HueNeutral500,
      fontSize: { xs: "1.125rem", md: "1.375rem" },
      lineHeight: 1.3,
      margin: 0,
    },
  },
  page: {
    alignItems: "center",
    backgroundColor: HueNeutralWhite,
    boxSizing: "border-box",
    display: "flex",
    flexDirection: "column",
    gap: { xs: Spacing4, md: Spacing7 },
    justifyContent: "center",
    minBlockSize: "100dvh",
    overflow: "hidden",
    paddingBlockEnd: {
      xs: `calc(${Spacing4} + 2rem)`,
      md: `calc(${Spacing6} + 3rem)`,
    },
    paddingBlockStart: { xs: Spacing4, md: Spacing6 },
    paddingInline: { xs: Spacing4, md: Spacing6 },
    width: "100%",
  },
} satisfies Record<string, SxProps<Theme>>;
