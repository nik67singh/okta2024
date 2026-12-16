"use client";

import React from "react";
import { Box, CircularProgress } from "@okta/odyssey-react-mui";

import { DataDashboard } from "@/features/udp-rag/components/data-dashboard";
import { appRouteTranslations } from "../translations";

function UdpRagLoadingState() {
  return (
    <Box
      aria-live="polite"
      role="status"
      sx={{ display: "flex", justifyContent: "center", py: 6 }}
    >
      <CircularProgress ariaLabel={appRouteTranslations.loading.udpRag()} />
    </Box>
  );
}

// /udp-rag — UDP-owned RAG module: schema-versioned data sources and collections.
export default function UDPRagPage(): React.ReactNode {
  return (
    <React.Suspense fallback={<UdpRagLoadingState />}>
      <DataDashboard />
    </React.Suspense>
  );
}
