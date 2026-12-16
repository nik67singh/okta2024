"use client";

import React from "react";
import { Box, CircularProgress } from "@okta/odyssey-react-mui";

import ErrorBoundary from "@/components/ErrorBoundary";
import { ToolsDashboard } from "@/features/tools/components/tools-dashboard";
import { appRouteTranslations } from "../translations";

function ToolsLoadingState() {
  return (
    <Box
      aria-live="polite"
      role="status"
      sx={{ display: "flex", justifyContent: "center", py: 6 }}
    >
      <CircularProgress ariaLabel={appRouteTranslations.loading.mcpServers()} />
    </Box>
  );
}

/**
 * The /tools page.
 * Contains the list of tools the user has access to.
 */
export default function ToolsPage(): React.ReactNode {
  return (
    <React.Suspense fallback={<ToolsLoadingState />}>
      <ErrorBoundary>
        <ToolsDashboard />
      </ErrorBoundary>
    </React.Suspense>
  );
}
