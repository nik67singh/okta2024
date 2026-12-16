import type { Metadata } from "next";
import "../globals.css";
import React from "react";
import { NuqsAdapter } from "nuqs/adapters/next/app";
import { RoleBasedStudioShell } from "@/components/sidebar/RoleBasedStudioShell";
import { AuthProvider } from "@/providers/Auth";
import { CapabilityProvider } from "@/providers/Capability";
import { AuthGuard } from "@/components/AuthGuard";
import { Pendo } from "@/components/Pendo";
import { ThreadUpdateProvider } from "@/contexts/ThreadUpdateContext";
import { NavigationGuardProvider } from "next-navigation-guard";

export const metadata: Metadata = {
  title: "Okta One Studio",
  description: "Okta One Studio - Coworker Builder Platform",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <NuqsAdapter>
      <AuthProvider>
        <CapabilityProvider>
          <Pendo />
          <AuthGuard>
            <ThreadUpdateProvider>
              <NavigationGuardProvider>
                <RoleBasedStudioShell>{children}</RoleBasedStudioShell>
              </NavigationGuardProvider>
            </ThreadUpdateProvider>
          </AuthGuard>
        </CapabilityProvider>
      </AuthProvider>
    </NuqsAdapter>
  );
}
