"use client";

import { Status, type StatusProps } from "@okta/odyssey-react-mui";

const STATUS_SEVERITIES: Record<string, StatusProps["severity"]> = {
  active: "success",
  approved: "success",
  ready: "success",
  healthy: "success",
  deactivated: "warning",
  inactive: "warning",
  draft: "default",
  disabled: "error",
  error: "error",
  failed: "error",
  rejected: "error",
  pending: "warning",
  discovering: "info",
  staging: "info",
};

export type ResourceStatusProps = Pick<StatusProps, "label" | "testId"> & {
  status: string | null | undefined;
};

/**
 * Shared lifecycle status presentation for Studio resources.
 * Keep all status-to-severity decisions here so lists, drawers and pickers stay consistent.
 */
export function ResourceStatus({ label, status, testId }: ResourceStatusProps) {
  const normalizedStatus = status?.trim().toLowerCase() ?? "";
  const normalizedLabel = label.trim();

  if (
    !normalizedStatus ||
    normalizedStatus === "-" ||
    !normalizedLabel ||
    normalizedLabel === "-"
  ) {
    return normalizedLabel || "-";
  }

  return (
    <Status
      label={normalizedLabel.toUpperCase()}
      severity={STATUS_SEVERITIES[normalizedStatus] ?? "default"}
      testId={testId}
      variant="pill"
    />
  );
}
