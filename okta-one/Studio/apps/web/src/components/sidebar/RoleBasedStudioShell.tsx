"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";

import { ReviewerChatApp } from "@/features/eval-new/play/ReviewerChatApp";
import { useCapabilityContext } from "@/providers/Capability";
import { SidebarLayout } from ".";

export function RoleBasedStudioShell({
  children,
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { access, isLoading, isReviewerOnly } = useCapabilityContext();
  const isInitialAccessLoad = isLoading && !access;
  const isReviewerChatPath =
    pathname === "/" || pathname.startsWith("/thread/");

  useEffect(() => {
    if (isInitialAccessLoad) return;
    if (isReviewerOnly && !isReviewerChatPath) router.replace("/");
    if (!isReviewerOnly && pathname.startsWith("/thread/")) {
      router.replace(`/play${pathname}`);
    }
  }, [
    isInitialAccessLoad,
    isReviewerChatPath,
    isReviewerOnly,
    pathname,
    router,
  ]);

  if (isInitialAccessLoad) return null;

  if (isReviewerOnly) return <ReviewerChatApp />;

  if (pathname.startsWith("/thread/")) return null;

  return <SidebarLayout>{children}</SidebarLayout>;
}
