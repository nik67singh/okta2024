import React from "react";
import { AuthProvider } from "@/providers/Auth";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Okta One Studio - Sign In",
  description: "Okta One Studio - Coworker Builder Platform",
};

export default function Layout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return <AuthProvider>{children}</AuthProvider>;
}
