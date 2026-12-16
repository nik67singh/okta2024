import type React from "react";
import type { SyntheticEvent } from "react";

export type StudioNavItem = {
  groups?: string[];
  href?: string;
  id: string;
  isDisabled?: boolean;
  label: string;
  /** Shown only to Studio Super Admins. Courtesy, not security: the server enforces the role. */
  requiresSuperAdmin?: boolean;
  startIcon?: React.ReactElement;
  nestedNavItems?: StudioNavItem[];
  /** For an action item without an href; link items navigate instead. */
  onClick?: (event: SyntheticEvent) => void;
  selectedPaths?: string[];
};

export type StudioNavVisibilityContext = {
  onNavigate?: (href: string, event: SyntheticEvent) => void;
  isSuperAdmin?: boolean;
  pathname: string;
  permissions: string[];
};
