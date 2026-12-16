import {
  type SyntheticEvent,
  type MouseEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { usePathname, useRouter } from "next/navigation";
import useMediaQuery from "@mui/material/useMediaQuery";
import { SideNav, type SideNavItem } from "@okta/odyssey-react-mui/ui-shell";

import { adminTranslations } from "@/features/admin/translations";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { usePendoActive } from "@/lib/pendo";
import { StudioLogo } from "../atoms/StudioLogo";
import { StudioUserFooter } from "../molecules/StudioUserFooter";
import { StudioNavRail } from "./StudioNavRail";
import {
  getAdminNavItems,
  getPrimaryNavItems,
  getReviewerNavItems,
  getToolkitNavItems,
} from "../nav-items";
import { createSideNavSection, createVisibleSideNavItems } from "../nav-utils";
import { sidebarTranslations } from "../translations";
// Odyssey's own key, so the choice survives reloads within the session either way.
const COLLAPSED_STORAGE_KEY = "__uiShell-sideNav-isCollapsed";

function storeIsCollapsed(isCollapsed: boolean) {
  try {
    window.sessionStorage.setItem(COLLAPSED_STORAGE_KEY, String(isCollapsed));
  } catch {
    // Storage can be unavailable (e.g. privacy mode); the nav still toggles for this page.
  }
}

export function StudioSideNav() {
  const isNarrowScreen = useMediaQuery("(max-width: 899px)", { noSsr: true });
  const [isNarrowExpanded, setIsNarrowExpanded] = useState(false);
  const [isCollapsed, setIsCollapsed] = useState(() => {
    try {
      return (
        typeof window !== "undefined" &&
        window.sessionStorage.getItem(COLLAPSED_STORAGE_KEY) === "true"
      );
    } catch {
      return false;
    }
  });
  // Swapping between the full nav and the rail unmounts the focused toggle, so focus follows it.
  const shouldMoveFocus = useRef(false);
  const navRegionRef = useRef<HTMLDivElement>(null);
  const collapse = useCallback(() => {
    storeIsCollapsed(true);
    shouldMoveFocus.current = true;
    setIsCollapsed(true);
    setIsNarrowExpanded(false);
  }, []);
  const expand = useCallback(() => {
    // Written before the full nav mounts, since Odyssey restores its state from this key.
    storeIsCollapsed(false);
    shouldMoveFocus.current = true;
    setIsCollapsed(false);
    setIsNarrowExpanded(true);
  }, []);
  useEffect(() => {
    if (!isNarrowScreen) setIsNarrowExpanded(false);
  }, [isNarrowScreen]);
  useEffect(() => {
    if (!shouldMoveFocus.current) return;
    shouldMoveFocus.current = false;
    navRegionRef.current
      ?.querySelector<HTMLElement>(
        isCollapsed
          ? '[data-se="studio-side-nav-rail-expand"]'
          : "button[aria-controls='side-nav-expandable']",
      )
      ?.focus();
  }, [isCollapsed]);
  const pathname = usePathname();
  const router = useRouter();
  const { isAuthenticated, permissions, signIn, signOut, user } =
    useAuthContext();
  const capability = useCapabilityContext();
  // The same rule as the profile badge: claim the role only once access has loaded cleanly,
  // so a stale flag during loading, after an error or after sign-out never reveals the link.
  const isSuperAdmin =
    isAuthenticated &&
    Boolean(capability.access) &&
    !capability.isLoading &&
    !capability.error &&
    capability.isSuperAdmin;
  const isReviewerOnly = capability.isReviewerOnly;
  const isPendoActive = usePendoActive();
  const prefetched = useRef(new Map<string, number>());
  const prefetch = useCallback(
    (href: string) => {
      if (Date.now() - (prefetched.current.get(href) ?? 0) < 20_000) return;
      prefetched.current.set(href, Date.now());
      router.prefetch(href);
    },
    [router],
  );
  const prefetchDestination = useCallback(
    (event: SyntheticEvent) => {
      const link =
        event.target instanceof Element
          ? event.target.closest("a[href]")
          : null;
      if (
        !(link instanceof HTMLAnchorElement) ||
        link.getAttribute("aria-disabled") === "true" ||
        (link.target && link.target !== "_self")
      )
        return;
      const url = new URL(link.href);
      if (url.origin !== window.location.origin || url.pathname === pathname)
        return;
      const href = `${url.pathname}${url.search}`;
      prefetch(href);
    },
    [pathname, prefetch],
  );

  const handleNavigate = useCallback(
    (href: string, event: SyntheticEvent) => {
      const click = event as MouseEvent;
      if (
        event.defaultPrevented ||
        click.button !== 0 ||
        click.metaKey ||
        click.ctrlKey ||
        click.shiftKey ||
        click.altKey
      )
        return;
      event.preventDefault();
      if (href === pathname) return;
      router.push(href);
    },
    [pathname, router],
  );

  const sideNavItems = useMemo<SideNavItem[]>(() => {
    if (isReviewerOnly) {
      return createVisibleSideNavItems(getReviewerNavItems(), {
        onNavigate: handleNavigate,
        pathname,
        permissions,
      });
    }

    const primaryNavItems = getPrimaryNavItems();
    const toolkitNavItems = getToolkitNavItems({
      showQuickStartGuide: isPendoActive,
    });
    const adminNavItems = createVisibleSideNavItems(getAdminNavItems(), {
      isSuperAdmin,
      onNavigate: handleNavigate,
      pathname,
      permissions,
    });

    return [
      ...createVisibleSideNavItems(primaryNavItems, {
        isSuperAdmin,
        onNavigate: handleNavigate,
        pathname,
        permissions,
      }),
      createSideNavSection(
        "toolkit-section",
        sidebarTranslations.nav.toolkit(),
      ),
      ...createVisibleSideNavItems(toolkitNavItems, {
        isSuperAdmin,
        onNavigate: handleNavigate,
        pathname,
        permissions,
      }),
      // A section of its own, so it never reads as part of the everyday toolkit.
      ...(adminNavItems.length
        ? [
            createSideNavSection("admin-section", adminTranslations.nav()),
            ...adminNavItems,
          ]
        : []),
    ];
  }, [
    handleNavigate,
    isPendoActive,
    isReviewerOnly,
    isSuperAdmin,
    pathname,
    permissions,
  ]);

  const renderFooter = (isCompact = false) => (
    <StudioUserFooter
      isAuthenticated={isAuthenticated}
      isCompact={isCompact}
      signIn={signIn}
      signOut={signOut}
      user={user}
    />
  );

  return (
    <div
      ref={navRegionRef}
      style={{ display: "contents" }}
      onPointerOver={prefetchDestination}
      onFocusCapture={prefetchDestination}
    >
      {isCollapsed || (isNarrowScreen && !isNarrowExpanded) ? (
        <StudioNavRail
          footer={renderFooter(true)}
          items={sideNavItems}
          onExpand={expand}
        />
      ) : (
        <SideNav
          isCollapsible
          isCollapsed={false}
          onCollapse={collapse}
          onExpand={expand}
          hasSessionStorageState
          footerComponent={renderFooter()}
          hasCustomFooter
          logoProps={{
            logoComponent: <StudioLogo />,
            href: "/",
            ariaLabel: sidebarTranslations.logo.home(),
            onClick: (event) => handleNavigate("/", event),
          }}
          sideNavItems={sideNavItems}
          testId="studio-side-nav"
        />
      )}
    </div>
  );
}
