import { UDP_RAG_ADMIN_GROUP } from "@/lib/rag-groups";
import {
  DashboardNavIcon,
  DatabaseNavIcon,
  DigitalCoworkersNavIcon,
  ExpertAgentsNavIcon,
  ObservabilityNavIcon,
  QuickStartGuideNavIcon,
  TestAndEvalNavIcon,
  ToolsNavIcon,
} from "./atoms/StudioNavIcons";
import { adminTranslations } from "@/features/admin/translations";
import { sidebarTranslations } from "./translations";
import type { StudioNavItem } from "./types";

export function getPrimaryNavItems(): StudioNavItem[] {
  return [
    {
      href: "/",
      id: "dashboard",
      label: sidebarTranslations.nav.dashboard(),
      startIcon: <DashboardNavIcon />,
    },
    {
      href: "/digital-coworkers",
      id: "digital-coworkers",
      label: sidebarTranslations.nav.digitalCoworkers(),
      startIcon: <DigitalCoworkersNavIcon />,
    },
    {
      href: "/coworker-skills",
      id: "expert-agents",
      label: sidebarTranslations.nav.expertAgents(),
      startIcon: <ExpertAgentsNavIcon />,
    },
  ];
}

export function getToolkitNavItems({
  showQuickStartGuide = false,
}: { showQuickStartGuide?: boolean } = {}): StudioNavItem[] {
  return [
    {
      href: "/tools",
      id: "tools",
      label: sidebarTranslations.nav.tools(),
      startIcon: <ToolsNavIcon />,
    },
    {
      href: "/udp-rag?dataSourceOwnership=mine&collectionOwnership=mine",
      id: "udp-data",
      label: sidebarTranslations.nav.udpData(),
      selectedPaths: ["/udp-rag"],
      startIcon: <DatabaseNavIcon />,
    },
    {
      id: "test-and-eval",
      label: sidebarTranslations.nav.testAndEval(),
      startIcon: <TestAndEvalNavIcon />,
      nestedNavItems: [
        {
          href: "/play",
          id: "play",
          label: sidebarTranslations.nav.play(),
          selectedPaths: ["/eval-new/play"],
        },
        {
          href: "/datasets",
          id: "test",
          label: sidebarTranslations.nav.datasets(),
          selectedPaths: [
            "/eval-new/dataset-experiments",
            "/eval-new/experiments",
          ],
        },
      ],
    },
    {
      href: "/observability",
      id: "observability",
      label: sidebarTranslations.nav.observability(),
      startIcon: <ObservabilityNavIcon />,
    },
    {
      groups: [UDP_RAG_ADMIN_GROUP],
      href: "/test-rag",
      id: "test-udp-rag",
      label: sidebarTranslations.nav.testUdpRag(),
    },
    // Last, so it always sits at the bottom of the toolkit, below Observability. Only while
    // Pendo is on: without it the guide can't start.
    ...(showQuickStartGuide
      ? [
          {
            id: "quick-start-guide",
            label: sidebarTranslations.nav.quickStartGuide(),
            // Intentionally empty: Pendo admin attaches the walkthrough to this item.
            onClick: () => {},
            startIcon: <QuickStartGuideNavIcon />,
          },
        ]
      : []),
  ];
}

export function getReviewerNavItems(): StudioNavItem[] {
  return [
    {
      href: "/play",
      id: "play",
      label: sidebarTranslations.nav.play(),
      startIcon: <TestAndEvalNavIcon />,
    },
  ];
}

export function getAdminNavItems(): StudioNavItem[] {
  return [
    {
      href: "/admin",
      id: "admin",
      label: adminTranslations.nav(),
      requiresSuperAdmin: true,
    },
  ];
}
