import type { ComponentPropsWithoutRef } from "react";
import { styled } from "@mui/material/styles";

const NAV_ICON_ROOT = "/icons/navigation";

type NavIconProps = Omit<ComponentPropsWithoutRef<"span">, "children">;

const NavIconRoot = styled("span")({
  alignItems: "center",
  blockSize: "1.5rem",
  display: "inline-flex",
  flexShrink: 0,
  inlineSize: "1.5rem",
  justifyContent: "center",
  lineHeight: 0,
  "& img": { display: "block", flexShrink: 0 },
  "& [data-nav-icon-selected]": { display: "none" },
  '[aria-current="page"] & [data-nav-icon-default]': { display: "none" },
  '[aria-current="page"] & [data-nav-icon-selected]': { display: "block" },
  '[data-nav-selected="true"] & [data-nav-icon-default]': { display: "none" },
  '[data-nav-selected="true"] & [data-nav-icon-selected]': { display: "block" },
  '.nav-accordion:has([aria-current="page"]) > .nav-accordion-summary & [data-nav-icon-default]':
    { display: "none" },
  '.nav-accordion:has([aria-current="page"]) > .nav-accordion-summary & [data-nav-icon-selected]':
    { display: "block" },
});

function StudioNavIcon({
  name,
  height = 18,
  width = 18,
  ...props
}: NavIconProps & {
  name: string;
  height?: number;
  width?: number;
}) {
  return (
    <NavIconRoot
      aria-hidden="true"
      data-studio-nav-icon=""
      {...props}
    >
      {/* Static SVG assets avoid rasterization and preserve the supplied viewBox. */}
      <img
        alt=""
        data-nav-icon-default=""
        height={height}
        src={`${NAV_ICON_ROOT}/${name}.svg`}
        width={width}
      />
      <img
        alt=""
        data-nav-icon-selected=""
        height={height}
        src={`${NAV_ICON_ROOT}/${name}-selected.svg`}
        width={width}
      />
    </NavIconRoot>
  );
}

export const DashboardNavIcon = (props: NavIconProps) => (
  <StudioNavIcon
    name="dashboard"
    {...props}
  />
);

export const ExpertAgentsNavIcon = (props: NavIconProps) => (
  <NavIconRoot
    aria-hidden="true"
    data-studio-nav-icon=""
    {...props}
  >
    <span
      style={{
        backgroundColor: "currentColor",
        display: "block",
        height: 18,
        mask: "url('/icons/navigation/coworker-skills.svg') center / contain no-repeat",
        WebkitMask:
          "url('/icons/navigation/coworker-skills.svg') center / contain no-repeat",
        width: 18,
      }}
    />
  </NavIconRoot>
);

export const DigitalCoworkersNavIcon = (props: NavIconProps) => (
  <StudioNavIcon
    height={18}
    name="expert-agents"
    width={14}
    {...props}
  />
);

export const ToolsNavIcon = (props: NavIconProps) => (
  <StudioNavIcon
    name="tools"
    {...props}
  />
);

export const DatabaseNavIcon = (props: NavIconProps) => (
  <StudioNavIcon
    name="data"
    {...props}
  />
);

export const TestAndEvalNavIcon = (props: NavIconProps) => (
  <StudioNavIcon
    name="test-and-eval"
    {...props}
  />
);

export const ObservabilityNavIcon = (props: NavIconProps) => (
  <StudioNavIcon
    height={15}
    name="observability"
    {...props}
  />
);

export const QuickStartGuideNavIcon = (props: NavIconProps) => (
  <StudioNavIcon
    name="quick-start-guide"
    {...props}
  />
);
