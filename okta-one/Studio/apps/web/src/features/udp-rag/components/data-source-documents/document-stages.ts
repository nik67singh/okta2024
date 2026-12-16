import type { StatusProps } from "@okta/odyssey-react-mui";

// Pipeline stages a document moves through during ingestion. These are not the
// four data source lifecycle statuses, so they keep their own severity map.
export const DOCUMENT_STAGES = [
  "indexed",
  "embedded",
  "chunked",
  "classified",
  "markdown_created",
  "raw",
  "failed",
  "deleted",
] as const;

const STAGE_SEVERITY: Record<string, StatusProps["severity"]> = {
  indexed: "success",
  embedded: "info",
  chunked: "info",
  classified: "warning",
  markdown_created: "warning",
  raw: "default",
  failed: "error",
  deleted: "default",
};

export function documentStageSeverity(stage: string): StatusProps["severity"] {
  return STAGE_SEVERITY[stage] ?? "default";
}
