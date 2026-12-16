"use client";

import React from "react";
import { DataSourceEditor } from "@/features/udp-rag/components/data-source-editor";
import { AuthProvider } from "@/providers/Auth";
import { CapabilityProvider } from "@/providers/Capability";

export default function AddDataSourceHarnessPage() {
  return (
    <AuthProvider>
      <CapabilityProvider>
        <DataSourceEditor mode="add" />
      </CapabilityProvider>
    </AuthProvider>
  );
}
