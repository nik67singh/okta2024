"use client";

import type { ReactNode } from "react";
import type { SxProps, Theme } from "@mui/material";
import { Box } from "@okta/odyssey-react-mui";
import {
  BorderColorDisplay,
  BorderRadiusOuter,
  BorderStyleMain,
  BorderWidthMain,
  HueNeutralWhite,
  Spacing4,
} from "@okta/odyssey-design-tokens";

export function ListingDataViewFrame({
  children,
  sx,
}: {
  children: ReactNode;
  sx?: SxProps<Theme>;
}) {
  return (
    <Box
      testId="listing-data-view-frame"
      sx={[
        {
          backgroundColor: HueNeutralWhite,
          borderColor: HueNeutralWhite,
          borderRadius: BorderRadiusOuter,
          borderStyle: BorderStyleMain,
          borderWidth: BorderWidthMain,
          overflow: "hidden",
          width: "100%",
          "& > div": {
            gap: 0,
          },
          "& > div > *": {
            backgroundColor: HueNeutralWhite,
            padding: Spacing4,
          },
          "& > div > * + *": {
            borderBlockStartColor: BorderColorDisplay,
            borderBlockStartStyle: BorderStyleMain,
            borderBlockStartWidth: BorderWidthMain,
          },
        },
        ...(Array.isArray(sx) ? sx : [sx]),
      ]}
    >
      {children}
    </Box>
  );
}
