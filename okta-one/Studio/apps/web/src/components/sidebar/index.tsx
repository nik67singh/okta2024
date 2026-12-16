"use client";

import React, { useLayoutEffect } from "react";
import { usePathname } from "next/navigation";
import { Box } from "@okta/odyssey-react-mui";

import { MCPProvider } from "@/providers/MCP";
import { StudioSideNav } from "./organisms/StudioSideNav";
import { sidebarLayoutStyles } from "./index.styles";

interface SidebarLayoutProps {
  children: React.ReactNode;
}

export function SidebarLayout({ children }: SidebarLayoutProps) {
  const pathname = usePathname();

  useLayoutEffect(() => {
    const mainContent = document.getElementById("studio-main-content");
    if (mainContent) mainContent.scrollTop = 0;
  }, [pathname]);

  return (
    <MCPProvider>
      <Box
        id="studio-app-shell"
        sx={sidebarLayoutStyles.root}
        testId="studio-app-shell"
      >
        <Box
          id="studio-side-nav-region"
          sx={sidebarLayoutStyles.sideNavRegion}
          testId="studio-side-nav-region"
        >
          <StudioSideNav />
        </Box>
        <Box
          component="main"
          id="studio-main-content"
          sx={sidebarLayoutStyles.mainContent}
          testId="studio-main-content"
        >
          {children}
        </Box>
      </Box>
    </MCPProvider>
  );
}
