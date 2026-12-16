"use client";

import { useCallback, useEffect, useState } from "react";
import { Link, Status, type StatusProps } from "@okta/odyssey-react-mui";
import {
  ListingPageTemplate,
  type ListingColumn,
  type ListingFilter,
  type ListingQueryResult,
} from "@/components/common/listing";
import { translate } from "@/locales/translator";
import { apiClient } from "@/lib/apiClient";
import { DOCUMENT_STAGES, documentStageSeverity } from "./document-stages";
import type { DocumentRow } from "./types";

// Rows per listing page. The API is asked for exactly this many rows per request.
const DEFAULT_PAGE_SIZE = 10;

function formatDate(iso: string | null | undefined): string {
  if (!iso) return translate("studio.rag.documents.empty");
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

// Pipeline stage as an Odyssey Status pill. These are ingestion stages, not the
// data source lifecycle, so they keep their own severity map.
function StageStatus({ status }: { status: string | null | undefined }) {
  if (!status) return <>{translate("studio.rag.documents.empty")}</>;
  const severity: StatusProps["severity"] = documentStageSeverity(status);
  return (
    <Status
      label={translate(`studio.rag.documents.stage.${status}`)}
      severity={severity}
      variant="pill"
    />
  );
}

async function fetchDocumentPage(
  dataSourceId: string,
  limit: number,
  offset: number,
): Promise<{ items: DocumentRow[]; total: number }> {
  const data = await apiClient.rag.listDocumentsForDataSource(dataSourceId, {
    limit,
    offset,
  });
  return { items: data.items ?? [], total: data.total ?? 0 };
}

type DocumentsData = {
  dataSourceName: string;
  documents: DocumentRow[];
  total: number;
};

// The name only labels the page title, so a failed lookup falls back to the ID
// rather than failing the document load that runs alongside it.
async function fetchDataSourceName(dataSourceId: string): Promise<string> {
  try {
    const data = await apiClient.rag.getDataSource(dataSourceId);
    return data.name ?? dataSourceId;
  } catch {
    return dataSourceId;
  }
}

const stageFilter: ListingFilter<DocumentRow> = {
  id: "documentStage",
  label: translate("studio.rag.documents.filters.stage"),
  matcher: (row, value) => {
    const selected = Array.isArray(value) ? value : [value];
    const stage = row.pipeline?.status;
    return stage !== undefined && stage !== null && selected.includes(stage);
  },
  options: DOCUMENT_STAGES.map((stage) => ({
    label: translate(`studio.rag.documents.stage.${stage}`),
    value: stage,
  })),
  variant: "multi-select",
};

// Column sizing follows the datasource list: the title takes the spare width,
// the status and date columns keep a fixed footprint.
const columnSizes = {
  title: { grow: 2, minSize: 360, width: 480 },
  type: { grow: false, minSize: 110, width: 130 },
  status: { grow: false, minSize: 128, width: 152 },
  indexed: { grow: false, minSize: 140, width: 160 },
  firstSeen: { grow: false, minSize: 140, width: 160 },
  error: { grow: 1, minSize: 200, width: 240 },
};

// Dates sort chronologically by their timestamp; a missing date sorts first.
function toSortableTime(iso: string | null | undefined): number {
  return iso ? new Date(iso).getTime() : 0;
}

const columns: ListingColumn<DocumentRow>[] = [
  {
    id: "title",
    header: translate("studio.rag.documents.columns.title"),
    hasTextWrapping: true,
    renderCell: (row) => {
      const label =
        row.title || row.external_id || translate("studio.rag.documents.empty");
      if (!row.content_url) return <div>{label}</div>;
      return (
        <Link
          href={row.content_url}
          target="_blank"
          rel="noopener noreferrer"
        >
          {label}
        </Link>
      );
    },
    accessor: (row) => row.title || row.external_id || "",
    ...columnSizes.title,
  },
  {
    id: "type",
    header: translate("studio.rag.documents.columns.type"),
    renderCell: (row) =>
      row.item_type ?? translate("studio.rag.documents.empty"),
    accessor: (row) => row.item_type ?? "",
    ...columnSizes.type,
  },
  {
    id: "status",
    header: translate("studio.rag.documents.columns.status"),
    renderCell: (row) => <StageStatus status={row.pipeline?.status} />,
    accessor: (row) => row.pipeline?.status ?? "",
    ...columnSizes.status,
  },
  {
    id: "indexed",
    header: translate("studio.rag.documents.columns.indexed"),
    renderCell: (row) => formatDate(row.pipeline?.last_indexed_at),
    accessor: (row) => toSortableTime(row.pipeline?.last_indexed_at),
    ...columnSizes.indexed,
  },
  {
    id: "firstSeen",
    header: translate("studio.rag.documents.columns.firstSeen"),
    renderCell: (row) => formatDate(row.first_indexed_at),
    accessor: (row) => toSortableTime(row.first_indexed_at),
    ...columnSizes.firstSeen,
  },
  {
    id: "error",
    header: translate("studio.rag.documents.columns.error"),
    renderCell: (row) =>
      row.pipeline?.error_summary ?? translate("studio.rag.documents.empty"),
    accessor: (row) => row.pipeline?.error_summary ?? "",
    ...columnSizes.error,
  },
];

// Loads the data source name and every document page, since the shared listing
// pages and filters over the rows it is given. The API caps each request at 200,
// so a data source with up to 200 documents loads in a single request.
const API_MAX_PAGE_SIZE = 200;

// The first request returns the total, so the remaining pages are requested in
// parallel afterwards rather than one after another.
async function fetchAllDocuments(dataSourceId: string): Promise<DocumentsData> {
  const [name, first] = await Promise.all([
    fetchDataSourceName(dataSourceId),
    fetchDocumentPage(dataSourceId, API_MAX_PAGE_SIZE, 0),
  ]);
  const offsets: number[] = [];
  for (
    let offset = API_MAX_PAGE_SIZE;
    offset < first.total;
    offset += API_MAX_PAGE_SIZE
  ) {
    offsets.push(offset);
  }
  const remainingPages = await Promise.all(
    offsets.map((offset) =>
      fetchDocumentPage(dataSourceId, API_MAX_PAGE_SIZE, offset),
    ),
  );
  const documents = [
    ...first.items,
    ...remainingPages.flatMap((page) => page.items),
  ];
  return { dataSourceName: name, documents, total: first.total };
}

function useDocumentsQuery(
  dataSourceId: string,
): ListingQueryResult<DocumentsData> {
  const [data, setData] = useState<DocumentsData | undefined>(undefined);
  const [error, setError] = useState<unknown>(undefined);
  const [isLoading, setIsLoading] = useState(true);

  const load = useCallback(async () => {
    setIsLoading(true);
    setError(undefined);
    try {
      setData(await fetchAllDocuments(dataSourceId));
    } catch (cause) {
      setError(cause);
    } finally {
      setIsLoading(false);
    }
  }, [dataSourceId]);

  useEffect(() => {
    void load();
  }, [load]);

  return { data, error, isError: Boolean(error), isLoading, refetch: load };
}

export function DataSourceDocuments({
  dataSourceId,
}: {
  dataSourceId: string;
}) {
  const query = useDocumentsQuery(dataSourceId);

  return (
    <ListingPageTemplate<DocumentRow, DocumentsData>
      title={query.data?.dataSourceName ?? dataSourceId}
      description={translate("studio.rag.documents.description", {
        total: String(query.data?.total ?? 0),
      })}
      isFullWidth
      columns={columns}
      density="comfortable"
      emptyState={{
        description: translate("studio.rag.documents.emptyDescription"),
        title: translate("studio.rag.documents.emptyTitle"),
      }}
      errorState={{
        description: translate("studio.rag.documents.loadError"),
        title: translate("studio.rag.documents.errorTitle"),
      }}
      filters={[stageFilter]}
      getRowId={(row) => row.id}
      pagination={{ pageSize: DEFAULT_PAGE_SIZE, paginationType: "paged" }}
      search={{
        label: translate("studio.rag.documents.search"),
        matcher: (row, search) =>
          [row.title, row.external_id, row.item_type].some((value) =>
            value?.toLowerCase().includes(search.trim().toLowerCase()),
          ),
      }}
      source={{
        selectRows: (data) => data.documents,
        type: "query",
        useList: () => query,
      }}
    />
  );
}
