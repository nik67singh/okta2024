"use client";

import { Box, Tabs } from "@okta/odyssey-react-mui";
import type { ReactNode } from "react";
import { usePathTabs } from "@/components/common/navigation/usePathTabs";
import type { DetailPageTab } from "../types";
import { detailPageStyles as styles } from "../DetailPageTemplate.styles";

type Props = {
  tabs: readonly DetailPageTab[];
  label: string;
  notice?: ReactNode;
  contentVariant: "framed" | "unframed";
  transparentHeader?: boolean;
};

export function PathDetailPageTabs(props: Props & { basePath: string }) {
  const selection = usePathTabs(props.tabs, props.basePath);
  return (
    <DetailPageTabs
      {...props}
      {...selection}
    />
  );
}

export function DetailPageTabs({
  tabs,
  label,
  activeTabId,
  onTabChange,
  notice,
  contentVariant,
  transparentHeader,
}: Props & { activeTabId?: string; onTabChange: (id: string) => void }) {
  return (
    <Box
      sx={
        transparentHeader
          ? {
              ...styles.tabs,
              "& > .MuiTabs-root": {
                ...styles.tabs["& > .MuiTabs-root"],
                backgroundColor: "transparent",
              },
            }
          : styles.tabs
      }
    >
      <Tabs
        ariaLabel={label}
        value={activeTabId}
        onChange={(_, value) => onTabChange(String(value))}
        tabs={tabs.map((tab) => ({
          label: tab.label,
          value: tab.id,
          notificationCount: tab.notificationCount,
          notificationCountMax: tab.notificationCountMax,
          children: (
            <Box sx={styles.panelBody}>
              {notice}
              <Box sx={contentVariant === "framed" ? styles.frame : undefined}>
                {tab.content}
              </Box>
            </Box>
          ),
        }))}
      />
    </Box>
  );
}
