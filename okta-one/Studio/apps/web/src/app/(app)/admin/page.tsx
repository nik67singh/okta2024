"use client";

import React from "react";
import { Box, CircularProgress } from "@okta/odyssey-react-mui";

import ErrorBoundary from "@/components/ErrorBoundary";
import { AdminConsole } from "@/features/admin/components/AdminConsole";
import { adminTranslations } from "@/features/admin/translations";

function AdminLoadingState() {
  return (
    <Box
      aria-live="polite"
      role="status"
      sx={{ display: "flex", justifyContent: "center", py: 6 }}
    >
      <CircularProgress ariaLabel={adminTranslations.page.loading()} />
    </Box>
  );
}

/**
 * The /admin page: the Super Admin console. Only Super Admins see it; see AdminConsole.
 */
export default function AdminPage(): React.ReactNode {
  return (
    <React.Suspense fallback={<AdminLoadingState />}>
      <ErrorBoundary>
        <AdminConsole />
      </ErrorBoundary>
    </React.Suspense>
  );
}
