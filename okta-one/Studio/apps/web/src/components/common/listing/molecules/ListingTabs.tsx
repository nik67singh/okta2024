"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Tabs } from "@okta/odyssey-react-mui";
import { usePathTabs } from "@/components/common/navigation/usePathTabs";

import { listingTranslations } from "../translations";
import type { ListingTabConfig } from "../types";
import { ListingTableSection } from "../organisms/ListingTableSection";

export function PathListingTabs<TRow, TApiData>({
  tabs,
  basePath,
}: {
  tabs: Array<ListingTabConfig<TRow, TApiData>>;
  basePath: string;
}) {
  const { activeTabId, onTabChange } = usePathTabs(tabs, basePath);
  return (
    <ListingTabs
      tabs={tabs}
      activeTabId={activeTabId}
      onTabChange={onTabChange}
    />
  );
}

export function UrlListingTabs<TRow, TApiData>({
  tabs,
  queryParam,
}: {
  tabs: Array<ListingTabConfig<TRow, TApiData>>;
  queryParam: string;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const requestedTab = searchParams.get(queryParam);
  const activeTabId =
    tabs.find((tab) => tab.id === requestedTab && !tab.isDisabled)?.id ??
    tabs.find((tab) => !tab.isDisabled)?.id;

  useEffect(() => {
    if (!activeTabId || activeTabId === requestedTab) return;
    const params = new URLSearchParams(searchParams.toString());
    params.set(queryParam, activeTabId);
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  }, [activeTabId, pathname, queryParam, requestedTab, router, searchParams]);

  return (
    <ListingTabs
      tabs={tabs}
      activeTabId={activeTabId}
      onTabChange={(id) => {
        if (id === activeTabId) return;
        const params = new URLSearchParams(searchParams.toString());
        params.set(queryParam, id);
        router.push(`${pathname}?${params.toString()}`, { scroll: false });
      }}
    />
  );
}

export function ListingTabs<TRow, TApiData>({
  tabs,
  activeTabId,
  onTabChange,
}: {
  tabs: Array<ListingTabConfig<TRow, TApiData>>;
  activeTabId?: string;
  onTabChange?: (id: string) => void;
}) {
  const [selectedTab, setSelectedTab] = useState(
    tabs.find((tab) => !tab.isDisabled)?.id ?? "",
  );

  return (
    <Tabs
      ariaLabel={listingTranslations.tabs.ariaLabel()}
      onChange={(_, value) => {
        setSelectedTab(String(value));
        onTabChange?.(String(value));
      }}
      tabs={tabs.map((tab) => ({
        children:
          "content" in tab ? tab.content : <ListingTableSection config={tab} />,
        isDisabled: tab.isDisabled,
        label: tab.label,
        notificationCount: tab.notificationCount,
        value: tab.id,
      }))}
      value={activeTabId ?? selectedTab}
    />
  );
}
