"use client";

import { Box } from "@okta/odyssey-react-mui";
import { QuickActionsWidget } from "./QuickActions";
import { MyStatusWidget } from "./MyStatus";
import { QuickStartGuide } from "./QuickStartGuide";
import { quickActionsStyles as styles } from "./QuickActions.styles";

export function Dashboard() {
  return (
    <Box
      component="section"
      aria-label="Dashboard"
      sx={styles.page}
    >
      <QuickActionsWidget />
      <MyStatusWidget />
      <QuickStartGuide />
    </Box>
  );
}
