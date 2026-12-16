"use client";

import React from "react";
import { Box, CircularProgress } from "@okta/odyssey-react-mui";

import ErrorBoundary from "@/components/ErrorBoundary";
import { SkillsDashboard as SkillsDashboardNew } from "@/features/skills/components/skills-dashboard-new";
import { appRouteTranslations } from "../translations";

function CoworkerSkillsNewLoadingState() {
  return (
    <Box
      aria-live="polite"
      role="status"
      sx={{ display: "flex", justifyContent: "center", py: 6 }}
    >
      <CircularProgress
        ariaLabel={appRouteTranslations.loading.expertAgents()}
      />
    </Box>
  );
}

export default function CoworkerSkillsNewPage(): React.ReactNode {
  return (
    <React.Suspense fallback={<CoworkerSkillsNewLoadingState />}>
      <ErrorBoundary>
        <SkillsDashboardNew />
      </ErrorBoundary>
    </React.Suspense>
  );
}
