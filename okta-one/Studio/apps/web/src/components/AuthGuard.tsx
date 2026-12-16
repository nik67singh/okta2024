"use client";

import React, { useEffect, useState } from "react";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { OdysseyAppLoadingScreen } from "@/providers/OdysseyAppProvider";
import { useRouter, usePathname, useSearchParams } from "next/navigation";

interface AuthGuardProps {
  children: React.ReactNode;
}

export const AuthGuard: React.FC<AuthGuardProps> = ({ children }) => {
  const { isAuthenticated, isLoading } = useAuthContext();
  const { access, error: accessError } = useCapabilityContext();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [hasRedirected, setHasRedirected] = useState(false);

  useEffect(() => {
    const search = searchParams.toString();
    const fullPath = search ? `${pathname}?${search}` : pathname;

    if (!isLoading && !isAuthenticated && !hasRedirected) {
      setHasRedirected(true);
      router.push(`/signin?returnTo=${encodeURIComponent(fullPath)}`);
    }
  }, [
    isLoading,
    isAuthenticated,
    hasRedirected,
    router,
    pathname,
    searchParams,
  ]);

  const isStartupLoading =
    isLoading || (isAuthenticated && !access && !accessError);

  if (isStartupLoading) {
    return <OdysseyAppLoadingScreen />;
  }

  if (!isAuthenticated) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div>Redirecting to login...</div>
      </div>
    );
  }

  return <>{children}</>;
};
