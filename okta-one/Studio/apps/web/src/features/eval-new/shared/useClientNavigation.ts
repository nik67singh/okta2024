"use client";

import { useCallback, type MouseEvent } from "react";
import { useRouter } from "next/navigation";

/** Adapts Odyssey anchors to Next navigation without changing native new-tab behavior. */
export function useClientNavigation() {
  const router = useRouter();
  return useCallback(
    (event: MouseEvent<HTMLElement>) => {
      const anchor = event.currentTarget;
      const href = anchor.getAttribute("href");
      const target = anchor.getAttribute("target");
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey ||
        (target && target !== "_self") ||
        anchor.hasAttribute("download") ||
        !href ||
        !href.startsWith("/") ||
        href.startsWith("//")
      )
        return;
      event.preventDefault();
      if (anchor.getAttribute("aria-disabled") !== "true") router.push(href);
    },
    [router],
  );
}
