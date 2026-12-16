import type { ReactElement, ReactNode, SyntheticEvent } from "react";
import { styled } from "@mui/material/styles";
import Tooltip from "@mui/material/Tooltip";
import {
  BorderRadiusMain,
  HueBlue50,
  HueNeutral100,
  HueNeutral50,
  HueNeutralWhite,
  PalettePrimaryMain,
  TypographyColorAction,
  TypographyColorHeading,
} from "@okta/odyssey-design-tokens";
import { ExpandLeftIcon } from "@okta/odyssey-react-mui/icons";
import type { SideNavItem } from "@okta/odyssey-react-mui/ui-shell";

import { sidebarTranslations } from "../translations";

type RailEntry =
  | { id: string; isDivider: true }
  | {
      href?: string;
      id: string;
      isDisabled?: boolean;
      isDivider?: false;
      // A group is selected for one of its pages, so it isn't itself the current page.
      isGroup: boolean;
      isSelected: boolean;
      label: string;
      onClick?: (event: SyntheticEvent) => void;
      startIcon: ReactElement;
    };

const railItemStyles = {
  alignItems: "center",
  backgroundColor: "transparent",
  blockSize: "45px",
  border: 0,
  borderRadius: BorderRadiusMain,
  color: TypographyColorHeading,
  cursor: "pointer",
  display: "flex",
  inlineSize: "100%",
  justifyContent: "center",
  padding: 0,
  "&:hover": { backgroundColor: HueNeutral50 },
  "&:focus-visible": {
    boxShadow: `inset 0 0 0 2px ${PalettePrimaryMain}`,
    outline: "none",
  },
  '&[data-nav-selected="true"]': {
    backgroundColor: HueBlue50,
    color: TypographyColorAction,
  },
  '&[aria-disabled="true"]': { cursor: "default", opacity: 0.5 },
} as const;

const RailRoot = styled("nav")({
  backgroundColor: HueNeutralWhite,
  borderInlineEnd: `1px solid ${HueNeutral100}`,
  boxSizing: "border-box",
  display: "flex",
  flexDirection: "column",
  height: "100%",
  // Sizes follow the Figma rail; Studio's 14px root would shrink rem values.
  inlineSize: "50px",
});

const RailHeader = styled("div")({
  alignItems: "center",
  blockSize: "65px",
  display: "flex",
  flexShrink: 0,
  paddingInline: "0.25rem",
});

const RailList = styled("ul")({
  flex: "1 1 auto",
  listStyle: "none",
  margin: 0,
  overflowY: "auto",
  paddingBlock: "0.5rem",
  paddingInline: "0.25rem",
});

const RailDivider = styled("li")({
  borderBlockStart: `1px solid ${HueNeutral100}`,
  marginBlock: "0.5rem",
  marginInline: "0.25rem",
});

const RailLink = styled("a")(railItemStyles);

const RailButton = styled("button")(railItemStyles);

const RailFooter = styled("div")({
  display: "flex",
  flexShrink: 0,
  justifyContent: "center",
  paddingBlock: "0.75rem",
});

// The rail shows only items with an icon; the rest stay one click away in the expanded nav.
function getRailEntries(items: SideNavItem[]): RailEntry[] {
  const entries = items.flatMap<RailEntry>((item) => {
    if (item.isSectionHeader) return { id: item.id, isDivider: true };
    if (!item.startIcon) return [];
    if (item.nestedNavItems) {
      // A group has no page of its own, so its icon opens its first page.
      const firstPage = item.nestedNavItems.find((child) => child.href);
      if (!firstPage) return [];
      return {
        href: firstPage.href,
        id: item.id,
        isDisabled: item.isDisabled,
        isGroup: true,
        isSelected:
          Boolean(item.isSelected) ||
          item.nestedNavItems.some((child) => child.isSelected),
        label: item.label,
        onClick: firstPage.onClick,
        startIcon: item.startIcon,
      };
    }
    return {
      href: item.href,
      id: item.id,
      isDisabled: item.isDisabled,
      isGroup: false,
      isSelected: Boolean(item.isSelected),
      label: item.label,
      onClick: item.onClick,
      startIcon: item.startIcon,
    };
  });

  // Drop dividers left without items around them (e.g. a section whose items have no icons).
  return entries.filter(
    (entry, index) =>
      !entry.isDivider ||
      (index > 0 &&
        !entries[index - 1].isDivider &&
        entries.slice(index + 1).some((next) => !next.isDivider)),
  );
}

export function StudioNavRail({
  footer,
  items,
  onExpand,
}: {
  footer: ReactNode;
  items: SideNavItem[];
  onExpand: () => void;
}) {
  return (
    <RailRoot
      aria-label={sidebarTranslations.rail.label()}
      data-se="studio-side-nav-rail"
    >
      <RailHeader>
        <Tooltip
          describeChild
          placement="right"
          title={sidebarTranslations.rail.expand()}
        >
          <RailButton
            aria-expanded="false"
            aria-label={sidebarTranslations.rail.expand()}
            data-se="studio-side-nav-rail-expand"
            onClick={onExpand}
            type="button"
          >
            <ExpandLeftIcon />
          </RailButton>
        </Tooltip>
      </RailHeader>
      <RailList>
        {getRailEntries(items).map((entry) => {
          if (entry.isDivider)
            return (
              <RailDivider
                aria-hidden="true"
                key={entry.id}
              />
            );

          const handleClick = (event: SyntheticEvent) => {
            if (entry.isDisabled) {
              event.preventDefault();
              return;
            }
            entry.onClick?.(event);
          };
          const sharedProps = {
            "aria-disabled": entry.isDisabled ? ("true" as const) : undefined,
            "aria-label": entry.label,
            "data-nav-selected": entry.isSelected ? "true" : undefined,
            "data-se": `studio-side-nav-rail-${entry.id}`,
            onClick: handleClick,
          };

          return (
            <li key={entry.id}>
              {/* MUI's Tooltip, not Odyssey's: Odyssey only wires hover to Odyssey children.
                  describeChild keeps aria-label as the name instead of duplicating it. */}
              <Tooltip
                describeChild
                placement="right"
                title={entry.label}
              >
                {entry.href ? (
                  <RailLink
                    {...sharedProps}
                    aria-current={
                      entry.isSelected
                        ? entry.isGroup
                          ? "true"
                          : "page"
                        : undefined
                    }
                    href={entry.href}
                  >
                    {entry.startIcon}
                  </RailLink>
                ) : (
                  <RailButton
                    {...sharedProps}
                    type="button"
                  >
                    {entry.startIcon}
                  </RailButton>
                )}
              </Tooltip>
            </li>
          );
        })}
      </RailList>
      <RailFooter>{footer}</RailFooter>
    </RailRoot>
  );
}
