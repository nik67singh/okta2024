import type { ReactNode } from "react";
import type { SxProps, Theme } from "@mui/material";
import { Box, Heading3 } from "@okta/odyssey-react-mui";

import { myStatusStyles as styles } from "./MyStatus.styles";

type DashboardWidgetProps = {
  children: ReactNode;
  fillHeight?: boolean;
  headerSx?: SxProps<Theme>;
  isLoading?: boolean;
  shrinkToContent?: boolean;
  title: string;
};

/** Shared frame for independently loaded dashboard widgets. */
export function DashboardWidget({
  children,
  fillHeight = false,
  headerSx,
  isLoading = false,
  shrinkToContent = false,
  title,
}: DashboardWidgetProps) {
  return (
    <section
      aria-busy={isLoading}
      aria-label={title}
      style={
        fillHeight
          ? { height: "100%" }
          : shrinkToContent
            ? { alignSelf: "start" }
            : undefined
      }
    >
      <Box sx={[styles.card, fillHeight && styles.fillCard]}>
        <Box sx={[styles.header, ...(headerSx ? [headerSx] : [])]}>
          <Heading3>{title}</Heading3>
        </Box>
        {children}
      </Box>
    </section>
  );
}
