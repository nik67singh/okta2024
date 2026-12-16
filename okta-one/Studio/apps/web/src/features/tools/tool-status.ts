import type { StatusProps } from "@okta/odyssey-react-mui";
import { TOOL_STATUS_VALUES, type ToolStatus } from "@/types/studio-status";
import { toolsDashboardTranslations as text } from "./components/tools-dashboard/translations";

const TOOL_STATUS_LABELS: Record<ToolStatus, () => string> = {
  active: text.status.active,
  disabled: text.status.disabled,
  pending: text.status.pending,
};

const TOOL_STATUS_FILTER_LABELS: Record<ToolStatus, () => string> = {
  active: text.filters.active,
  disabled: text.filters.disabled,
  pending: text.filters.pending,
};

const TOOL_STATUS_SEVERITIES: Record<ToolStatus, StatusProps["severity"]> = {
  active: "success",
  disabled: "error",
  pending: "warning",
};

export function isKnownToolStatus(status: string): status is ToolStatus {
  return (TOOL_STATUS_VALUES as readonly string[]).includes(status);
}

/** Unknown backend strings are shown as-is so a newer status is still visible, just unstyled. */
export function getToolStatusLabel(status: string) {
  if (isKnownToolStatus(status)) return TOOL_STATUS_LABELS[status]();
  return status.trim() || text.common.notAvailable();
}

export function getToolStatusFilterLabel(status: string) {
  if (isKnownToolStatus(status)) return TOOL_STATUS_FILTER_LABELS[status]();
  return status.trim() || text.common.notAvailable();
}

export function getToolStatusSeverity(status: string): StatusProps["severity"] {
  const normalized = status.trim().toLowerCase();
  if (isKnownToolStatus(normalized)) return TOOL_STATUS_SEVERITIES[normalized];
  return "default";
}

/** One listing filter option per status, followed by any unknown statuses present in the data. */
export function getToolStatusFilterOptions(extraStatuses: string[] = []) {
  return Array.from(new Set([...TOOL_STATUS_VALUES, ...extraStatuses])).map(
    (status) => ({ label: getToolStatusFilterLabel(status), value: status }),
  );
}
