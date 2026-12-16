import { type MouseEvent, type ReactNode } from "react";
import { Link, type StatusProps } from "@okta/odyssey-react-mui";

import { OwnerCell } from "@/components/common/ownership/OwnerCell";
import { ResourceStatus } from "@/components/common/status";
import { getOwnerSummary } from "@/components/common/ownership/owner-summary";
import {
  PlainTextTooltip,
  type ListingColumn,
  type ListingFilter,
} from "@/components/common/listing";
import type { useCapabilityContext } from "@/providers/Capability";
import { formatDateTime, getDateTime } from "@/lib/format-date-time";
import {
  RAG_DISPLAY_STATUS_SEVERITIES,
  RAG_DISPLAY_STATUSES,
  toRagDisplayStatus,
} from "@/types/studio-status";
import { ragDashboardTranslations } from "./translations";
import type { RagCollectionWire, RagDataSourceWire } from "./index";

// Shared listing config for UDP RAG tables. Data sources and collections use the
// same cells, sizes, and filters; each page supplies its own row callbacks.

// A data source linked to a collection.
export type DataSourceRowConfig = {
  dataSource?: RagDataSourceWire;
  id: string;
  name: string;
};

export type RagResourceRow = {
  agentCount: number;
  collection?: RagCollectionWire;
  collectionName?: string;
  createdAt?: string | null;
  createdBy?: string | null;
  dataSource?: RagDataSourceWire;
  dataSourceCount: number;
  dataSourceNames: DataSourceRowConfig[];
  description: string;
  documentCount: number;
  id: string;
  connectorType?: string | null;
  kind: "collection" | "data-source";
  lastSyncedAt?: string | null;
  name: string;
  owner: string;
  owners: string[];
  skillNames: string[];
  sourceType: string;
  status: string;
  tags?: string[] | null;
  updatedAt?: string | null;
  updatedBy?: string | null;
  version?: number | string | null;
};

const DESCRIPTION_PREVIEW_LENGTH = 48;

export const columnSizes = {
  actions: { grow: false, maxSize: 64, minSize: 56, width: 56 },
  contentStatus: { grow: false, maxSize: 160, minSize: 128, width: 140 },
  dataSourceCount: { grow: false, maxSize: 180, minSize: 140, width: 160 },
  description: { grow: 1, maxSize: 300, minSize: 220 },
  name: { grow: 1, minSize: 240 },
  owners: { grow: 0.8, maxSize: 260, minSize: 180 },
  status: { grow: false, maxSize: 152, minSize: 112, width: 128 },
  updatedAt: { grow: false, maxSize: 192, minSize: 160, width: 176 },
} satisfies Record<string, Partial<ListingColumn<RagResourceRow>>>;

export function formatOptionalValue(value: string | number | null | undefined) {
  if (typeof value === "number") return String(value);

  return value?.trim() || ragDashboardTranslations.common.notAvailable();
}

export function formatDate(value: string | null | undefined) {
  return formatDateTime(value, ragDashboardTranslations.common.notAvailable());
}

export function normalizeSourceType(sourceType: string | null | undefined) {
  if (!sourceType) return ragDashboardTranslations.common.unknown();

  return sourceType
    .split(/[-_\s]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1).toLowerCase())
    .join(" ");
}

export function getStatusLabel(status: string) {
  const displayStatus = toRagDisplayStatus(status);
  if (displayStatus) return ragDashboardTranslations.status[displayStatus]();
  return formatOptionalValue(status);
}

export function getStatusSeverity(status: string): StatusProps["severity"] {
  const displayStatus = toRagDisplayStatus(status);
  if (displayStatus) return RAG_DISPLAY_STATUS_SEVERITIES[displayStatus];
  return "info";
}

export function getOwner(
  owners: string[] | undefined,
  createdBy: string | null | undefined,
) {
  return (
    owners?.find(Boolean) ??
    createdBy ??
    ragDashboardTranslations.common.unknown()
  );
}

export function getOwners(
  owners: string[] | undefined,
  createdBy: string | null | undefined,
) {
  const filteredOwners = owners?.filter(Boolean) ?? [];
  if (filteredOwners.length > 0) return filteredOwners;

  return [createdBy ?? ragDashboardTranslations.common.unknown()];
}

// Shared by the dashboard's Data sources tab and the collection form's Data
// sources table so both render the same row from the same wire record.
export function buildDataSourceRow(
  source: RagDataSourceWire,
  collectionName?: string,
): RagResourceRow {
  return {
    agentCount: source.agent_count ?? 0,
    collectionName:
      collectionName ?? ragDashboardTranslations.common.notAvailable(),
    createdAt: source.created_at,
    createdBy: source.created_by,
    dataSource: source,
    dataSourceCount: 0,
    dataSourceNames: [],
    description: source.description ?? "",
    documentCount: source.total_documents ?? 0,
    id: source.id,
    kind: "data-source",
    name: source.name,
    owner: getOwner(source.owners, source.created_by),
    owners: getOwners(source.owners, source.created_by),
    skillNames: [],
    sourceType: normalizeSourceType(source.connector_type),
    status: source.status ?? ragDashboardTranslations.common.unknown(),
    tags: source.tags,
    connectorType: source.connector_type,
    lastSyncedAt: source.last_synced_at,
    updatedAt: source.updated_at,
    updatedBy: source.updated_by,
  };
}

export function getDescriptionPreview(description: string) {
  if (description.length <= DESCRIPTION_PREVIEW_LENGTH) return description;

  return description.slice(0, DESCRIPTION_PREVIEW_LENGTH).trim() + "...";
}

export function DescriptionCell({ value }: { value: string }) {
  const description = value.trim();
  if (!description)
    return <>{ragDashboardTranslations.common.emptyDescription()}</>;

  return (
    <PlainTextTooltip text={description}>
      {getDescriptionPreview(description)}
    </PlainTextTooltip>
  );
}

export function ResourceNameCell({
  onOpenCollection,
  onOpenDataSource,
  row,
}: {
  onOpenCollection?: (row: RagResourceRow) => void;
  onOpenDataSource?: (row: RagResourceRow) => void;
  row: RagResourceRow;
}) {
  if (row.kind === "data-source") {
    // Without a handler there is nothing to open (the collection form lists
    // data sources for selection only), so a link would be a dead control.
    if (!onOpenDataSource) return <>{row.name}</>;

    const handleClick = (event: MouseEvent<HTMLAnchorElement>) => {
      event.preventDefault();
      onOpenDataSource?.(row);
    };

    return (
      <Link
        href={"#" + encodeURIComponent(row.id)}
        onClick={handleClick}
      >
        {row.name}
      </Link>
    );
  }

  const handleClick = (event: MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    onOpenCollection?.(row);
  };

  return (
    <Link
      href={"#" + encodeURIComponent(row.id)}
      onClick={handleClick}
    >
      {row.name}
    </Link>
  );
}

export function StatusCell({ status }: { status: string }) {
  const displayStatus = toRagDisplayStatus(status) ?? status;

  return (
    <ResourceStatus
      label={getStatusLabel(status)}
      status={displayStatus}
    />
  );
}

// Shows the data source's total document count, linked to its documents page.
// With no documents there is nothing to open, so it shows a dash. Collections
// have no documents page, so this cell is only used in the data source table.
export function ContentStatusCell({
  dataSourceId,
  documentCount,
}: {
  dataSourceId: string;
  documentCount: number;
}) {
  if (documentCount <= 0) {
    return <>{ragDashboardTranslations.common.emptyDescription()}</>;
  }
  return (
    <Link
      href={`/udp-rag/sources/${encodeURIComponent(dataSourceId)}/documents`}
    >
      {documentCount.toLocaleString("en-US")}
    </Link>
  );
}

export function OwnersCell({ owners }: { owners: string[] }) {
  const { ownerName, ownerNames } = getOwnerSummary({
    owners,
    createdBy: null,
    unknownLabel: ragDashboardTranslations.common.unknown(),
  });
  return (
    <OwnerCell
      ownerName={ownerName}
      ownerNames={ownerNames}
    />
  );
}

export function buildDataSourceColumns({
  includeLastSync = true,
  onOpenDataSource,
  renderActions,
}: {
  includeLastSync?: boolean;
  // Omit to render the name as plain text instead of a link.
  onOpenDataSource?: (row: RagResourceRow) => void;
  // Omit to leave out the actions column entirely.
  renderActions?: (row: RagResourceRow) => ReactNode;
} = {}): ListingColumn<RagResourceRow>[] {
  const columns: ListingColumn<RagResourceRow>[] = [
    {
      accessor: (row) => row.name,
      header: ragDashboardTranslations.columns.dataSources(),
      sortLabel: ragDashboardTranslations.sortLabels.dataSources(),
      id: "name",
      renderCell: (row) => (
        <ResourceNameCell
          onOpenDataSource={onOpenDataSource}
          row={row}
        />
      ),
      ...columnSizes.name,
    },
    {
      accessor: (row) => row.status,
      header: ragDashboardTranslations.columns.status(),
      sortLabel: ragDashboardTranslations.sortLabels.status(),
      id: "status",
      renderCell: (row) => <StatusCell status={row.status} />,
      ...columnSizes.status,
    },
    {
      accessor: (row) => row.description,
      header: ragDashboardTranslations.columns.description(),
      sortLabel: ragDashboardTranslations.sortLabels.description(),
      id: "description",
      renderCell: (row) => <DescriptionCell value={row.description} />,
      ...columnSizes.description,
    },
    {
      enableSorting: false,
      header: ragDashboardTranslations.columns.contentStatus(),
      id: "contentStatus",
      renderCell: (row) => (
        <ContentStatusCell
          dataSourceId={row.id}
          documentCount={row.documentCount}
        />
      ),
      ...columnSizes.contentStatus,
    },
    {
      accessor: (row) => row.owner,
      header: ragDashboardTranslations.columns.owners(),
      sortLabel: ragDashboardTranslations.sortLabels.owners(),
      id: "owner",
      renderCell: (row) => <OwnersCell owners={row.owners} />,
      ...columnSizes.owners,
    },
    {
      accessor: (row) => row.updatedAt,
      header: ragDashboardTranslations.columns.updatedAt(),
      sortLabel: ragDashboardTranslations.sortLabels.updatedAt(),
      id: "updatedAt",
      renderCell: (row) => formatDate(row.updatedAt),
      sortValue: (row) => getDateTime(row.updatedAt),
      ...columnSizes.updatedAt,
    },
    {
      accessor: (row) => row.lastSyncedAt,
      header: ragDashboardTranslations.columns.lastSyncTime(),
      sortLabel: ragDashboardTranslations.sortLabels.lastSyncTime(),
      id: "lastSyncedAt",
      renderCell: (row) =>
        formatDateTime(
          row.lastSyncedAt,
          ragDashboardTranslations.common.lastSyncNotAvailable(),
        ),
      sortValue: (row) => getDateTime(row.lastSyncedAt),
      ...columnSizes.updatedAt,
    },
    {
      accessor: (row) => row.sourceType,
      header: ragDashboardTranslations.columns.source(),
      sortLabel: ragDashboardTranslations.sortLabels.source(),
      id: "source",
      renderCell: (row) => row.sourceType,
      ...columnSizes.status,
    },
    {
      enableSorting: false,
      header: "",
      id: "actions",
      renderCell: (row) => renderActions?.(row) ?? null,
      ...columnSizes.actions,
    },
  ];

  return columns.filter(
    (column) =>
      (includeLastSync || column.id !== "lastSyncedAt") &&
      (renderActions !== undefined || column.id !== "actions"),
  );
}

export function buildCollectionColumns({
  onOpenCollection,
  renderActions,
}: {
  onOpenCollection: (row: RagResourceRow) => void;
  renderActions: (row: RagResourceRow) => ReactNode;
}): ListingColumn<RagResourceRow>[] {
  return [
    {
      accessor: (row) => row.name,
      header: ragDashboardTranslations.columns.collections(),
      sortLabel: ragDashboardTranslations.sortLabels.collections(),
      id: "name",
      renderCell: (row) => (
        <ResourceNameCell
          onOpenCollection={onOpenCollection}
          row={row}
        />
      ),
      ...columnSizes.name,
    },
    {
      accessor: (row) => row.status,
      header: ragDashboardTranslations.columns.status(),
      sortLabel: ragDashboardTranslations.sortLabels.status(),
      id: "status",
      renderCell: (row) => <StatusCell status={row.status} />,
      ...columnSizes.status,
    },
    {
      accessor: (row) => row.description,
      header: ragDashboardTranslations.columns.description(),
      sortLabel: ragDashboardTranslations.sortLabels.description(),
      id: "description",
      renderCell: (row) => <DescriptionCell value={row.description} />,
      ...columnSizes.description,
    },
    {
      accessor: (row) => row.dataSourceCount,
      header: ragDashboardTranslations.columns.dataSourceCount(),
      sortLabel: ragDashboardTranslations.sortLabels.dataSourceCount(),
      id: "dataSourceCount",
      renderCell: (row) => String(row.dataSourceCount),
      ...columnSizes.dataSourceCount,
    },
    {
      accessor: (row) => row.owner,
      header: ragDashboardTranslations.columns.owners(),
      sortLabel: ragDashboardTranslations.sortLabels.owners(),
      id: "owner",
      renderCell: (row) => <OwnersCell owners={row.owners} />,
      ...columnSizes.owners,
    },
    {
      accessor: (row) => row.updatedAt,
      header: ragDashboardTranslations.columns.updatedAt(),
      sortLabel: ragDashboardTranslations.sortLabels.updatedAt(),
      id: "updatedAt",
      renderCell: (row) => formatDate(row.updatedAt),
      sortValue: (row) => getDateTime(row.updatedAt),
      ...columnSizes.updatedAt,
    },
    {
      enableSorting: false,
      header: "",
      id: "actions",
      renderCell: (row) => renderActions?.(row) ?? null,
      ...columnSizes.actions,
    },
  ];
}

export function createStatusFilter(id: string): ListingFilter<RagResourceRow> {
  return {
    id,
    label: ragDashboardTranslations.filters.status(),
    matcher: (row, value) => {
      const selected = Array.isArray(value) ? value : [value];
      const displayStatus = toRagDisplayStatus(row.status);
      return displayStatus !== undefined && selected.includes(displayStatus);
    },
    options: RAG_DISPLAY_STATUSES.map((status) => ({
      label: getStatusLabel(status),
      value: status,
    })),
    variant: "multi-select",
  };
}

export function createSourceFilter(
  id: string,
  connectors: { label: string; value: string }[],
): ListingFilter<RagResourceRow> {
  return {
    id,
    label: ragDashboardTranslations.filters.source(),
    matcher: (row, value) => {
      const selected = Array.isArray(value) ? value : [value];
      return selected.includes(row.connectorType ?? "");
    },
    options: connectors,
    variant: "multi-select",
  };
}

export function createOwnershipFilter(
  id: string,
  entityType: "udp_data_collection" | "udp_data_source",
  mineLabel: string,
  owns: ReturnType<typeof useCapabilityContext>["owns"],
): ListingFilter<RagResourceRow> {
  return {
    id,
    label: ragDashboardTranslations.filters.ownership(),
    matcher: (row, value) => {
      const selected = Array.isArray(value) ? value : [value];
      return selected.includes("mine") ? owns(entityType, row.id) : true;
    },
    options: [{ label: mineLabel, value: "mine" }],
    variant: "select",
  };
}
