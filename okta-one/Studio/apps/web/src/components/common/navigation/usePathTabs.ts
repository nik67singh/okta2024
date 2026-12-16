"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

export function usePathTabs(tabs: readonly { id: string }[], basePath: string) {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const base = basePath.replace(/\/$/, "");
  const activeTabId =
    tabs.find(({ id }) => {
      const path = `${base}/${id}`;
      return pathname === path || pathname.startsWith(`${path}/`);
    })?.id ?? tabs[0]?.id;

  return {
    activeTabId,
    onTabChange: (id: string) => {
      if (id === activeTabId || !tabs.some((tab) => tab.id === id)) return;
      const query = searchParams.toString();
      router.push(`${base}/${id}${query ? `?${query}` : ""}`, {
        scroll: false,
      });
    },
  };
}
