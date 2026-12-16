import type { SideNavItem } from "@okta/odyssey-react-mui/ui-shell";

import type { StudioNavItem, StudioNavVisibilityContext } from "./types";

export function createSideNavSection(id: string, label: string): SideNavItem {
  return {
    id,
    isSectionHeader: true,
    label,
  };
}

export function createVisibleSideNavItems(
  items: StudioNavItem[],
  {
    isSuperAdmin = false,
    onNavigate,
    pathname,
    permissions,
  }: StudioNavVisibilityContext,
): SideNavItem[] {
  return items
    .filter(
      (item) =>
        (!item.groups ||
          item.groups.some((group) => permissions.includes(group))) &&
        (!item.requiresSuperAdmin || isSuperAdmin),
    )
    .flatMap<SideNavItem>((item) => {
      const sideNavItem = {
        id: item.id,
        isDisabled: item.isDisabled,
        isSelected: [item.href, ...(item.selectedPaths ?? [])].some(
          (path) => path != null && isSelectedPath(pathname, path),
        ),
        label: item.label,
        startIcon: item.startIcon,
      };

      if (item.nestedNavItems) {
        const nestedNavItems = createVisibleSideNavItems(item.nestedNavItems, {
          isSuperAdmin,
          onNavigate,
          pathname,
          permissions,
        });
        return nestedNavItems.length
          ? [{ ...sideNavItem, isDefaultExpanded: true, nestedNavItems }]
          : [];
      }

      if (item.href) {
        return {
          ...sideNavItem,
          href: item.href,
          onClick: onNavigate
            ? (event) => onNavigate(item.href as string, event)
            : undefined,
        };
      }

      return item.onClick
        ? { ...sideNavItem, onClick: item.onClick }
        : sideNavItem;
    });
}

function isSelectedPath(pathname: string, href: string) {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}
