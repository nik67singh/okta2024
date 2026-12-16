import { useCallback, useEffect, useMemo, useState } from "react";
import { Box, Heading4, Paragraph, Radio } from "@okta/odyssey-react-mui";
import { DataView, type DataGetDataType } from "@okta/odyssey-react-mui/labs";
import { DismissibleCallout } from "@/components/common/feedback";
import { ResourceStatus } from "@/components/common/status";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { PlainTextTooltip } from "@/components/common/listing";
import { useAllCollections } from "@/features/collections/useAllCollections";
import { DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE } from "../constants";
import { createExpertAgentNewTranslations as t } from "../translations";
import type { ExpertAgentDraft } from "../types";
import type { UnifiedCollectionOption } from "@/features/collections/unified-collection";
import { chooseDataCollectionsStepStyles as styles } from "./ChooseDataCollectionsStep.styles";

type ChooseDataCollectionsStepProps = {
  context: WorkflowStepContext<ExpertAgentDraft>;
};

type CollectionDetailLike = {
  datasource_name?: string;
  datasource_type?: string;
  id?: string;
  name?: string;
  status?: string;
};

type CollectionRow = {
  collection: UnifiedCollectionOption;
  collectionName: string;
  dataSourceCount: number;
  dataSources: string;
  description: string;
  id: string;
  status: string;
};

function getCollectionRows(
  collections: UnifiedCollectionOption[],
): CollectionRow[] {
  return collections.map((collection) => ({
    collection,
    collectionName: collection.name,
    dataSourceCount:
      collection.details?.length ?? collection.dataSourceIds?.length ?? 0,
    dataSources: String(
      collection.details?.length ?? collection.dataSourceIds?.length ?? 0,
    ),
    description: collection.description?.trim() || "-",
    id: collection.id,
    status: collection.status?.trim() || "-",
  }));
}

function CollectionDescriptionCell({
  row,
}: {
  row: { original: CollectionRow };
}) {
  return (
    <PlainTextTooltip text={row.original.description}>
      {row.original.description}
    </PlainTextTooltip>
  );
}

function CollectionDetailPanel({ row }: { row: CollectionRow }) {
  const details: CollectionDetailLike[] = row.collection.details?.length
    ? row.collection.details
    : (row.collection.dataSourceIds ?? []).map((id) => ({ id }));

  return (
    <Box sx={styles.detailPanel}>
      <Paragraph>{t.dataCollections.columns.dataSources()}</Paragraph>
      {details.length ? (
        <Box sx={styles.detailSources}>
          {details.map((detail, index) => {
            const datasourceName =
              detail.datasource_name ??
              detail.datasource_type ??
              detail.name ??
              "-";
            const status = String(detail.status ?? "-");

            return (
              <Box
                key={String(detail.id ?? index)}
                sx={styles.detailSource}
              >
                <strong>{String(datasourceName)}</strong>
                <span>({status})</span>
              </Box>
            );
          })}
        </Box>
      ) : (
        <Paragraph>-</Paragraph>
      )}
    </Box>
  );
}

function StatusCell({ status }: { status: string }) {
  return (
    <ResourceStatus
      label={status}
      status={status}
    />
  );
}

export function ChooseDataCollectionsStep({
  context,
}: ChooseDataCollectionsStepProps) {
  const [isLoadErrorDismissed, setIsLoadErrorDismissed] = useState(false);
  const { collections, error, loading } = useAllCollections();
  const [filteredRowsCount, setFilteredRowsCount] = useState(0);
  const rows = useMemo(() => getCollectionRows(collections), [collections]);
  useEffect(() => {
    setFilteredRowsCount(rows.length);
  }, [rows.length]);

  const getData = useCallback(
    async ({
      page = 1,
      resultsPerPage = DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE,
      search,
      sort,
    }: DataGetDataType) => {
      const normalizedSearch = search?.trim().toLowerCase() ?? "";
      const matchingRows = normalizedSearch
        ? rows.filter((row) =>
            [row.collectionName, row.description, row.status].some((value) =>
              value.toLowerCase().includes(normalizedSearch),
            ),
          )
        : rows;
      const sortedRows = [...matchingRows];
      const activeSort = sort?.[0];

      if (activeSort) {
        sortedRows.sort((first, second) => {
          const result =
            activeSort.id === "dataSources"
              ? first.dataSourceCount - second.dataSourceCount
              : String(
                  first[activeSort.id as keyof CollectionRow] ?? "",
                ).localeCompare(
                  String(second[activeSort.id as keyof CollectionRow] ?? ""),
                );

          return activeSort.desc ? -result : result;
        });
      }

      await Promise.resolve();
      setFilteredRowsCount((currentCount) =>
        currentCount === sortedRows.length ? currentCount : sortedRows.length,
      );
      const start = (page - 1) * resultsPerPage;
      return sortedRows.slice(start, start + resultsPerPage);
    },
    [rows],
  );

  const dismissLoadError = useCallback(() => {
    setIsLoadErrorDismissed(true);
  }, []);

  const selectCollection = useCallback(
    (collectionId: string) => {
      context.updateData({ selectedCollectionId: collectionId });
    },
    [context],
  );

  const renderDetailPanel = useCallback(
    ({ row }: { row: { original: CollectionRow } }) => (
      <CollectionDetailPanel row={row.original} />
    ),
    [],
  );

  const columns = useMemo(
    () => [
      {
        Cell: ({ row }: { row: { original: CollectionRow } }) => (
          <Box sx={styles.selectionCell}>
            <Radio
              isChecked={context.data.selectedCollectionId === row.original.id}
              label={`Select ${row.original.collectionName}`}
              name="collection-selection"
              onChange={() => selectCollection(row.original.id)}
              value={row.original.id}
            />
          </Box>
        ),
        accessorKey: "selection",
        enableColumnActions: false,
        enableColumnFilter: false,
        enableHiding: false,
        enableSorting: false,
        header: "",
        id: "selection",
        maxSize: 56,
        minSize: 56,
        size: 56,
      },
      {
        accessorKey: "collectionName",
        enableSorting: true,
        grow: 1.2,
        header: t.dataCollections.columns.collection(),
        minSize: 260,
        size: 300,
      },
      {
        Cell: CollectionDescriptionCell,
        accessorKey: "description",
        enableSorting: true,
        grow: 1.4,
        header: t.dataCollections.columns.description(),
        minSize: 280,
        size: 340,
      },
      {
        accessorKey: "dataSources",
        enableSorting: true,
        grow: 0,
        header: t.dataCollections.columns.dataSources(),
        maxSize: 132,
        minSize: 112,
        size: 120,
      },
      {
        Cell: ({ row }: { row: { original: CollectionRow } }) => (
          <StatusCell status={row.original.status} />
        ),
        accessorKey: "status",
        enableSorting: true,
        grow: 0,
        header: t.dataCollections.columns.status(),
        maxSize: 132,
        minSize: 112,
        muiTableBodyCellProps: { align: "center" as const },
        muiTableHeadCellProps: { align: "center" as const },
        size: 120,
      },
    ],
    [context.data.selectedCollectionId, selectCollection],
  );

  return (
    <Box
      data-testid="choose-data-collections-step"
      sx={styles.root}
    >
      <Box sx={styles.table}>
        <Heading4>{t.dataCollections.title()}</Heading4>
        <p className="lite-paragraph">{t.dataCollections.description()}</p>
        {error && !isLoadErrorDismissed ? (
          <DismissibleCallout
            closeLabel={t.actions.dismissNotice()}
            onClose={dismissLoadError}
            role="alert"
            severity="error"
            text={t.dataCollections.error()}
            title={t.dataCollections.title()}
          />
        ) : rows.length === 0 && !loading ? (
          <Paragraph>{t.dataCollections.empty()}</Paragraph>
        ) : (
          <DataView<CollectionRow>
            availableLayouts={["table"]}
            getData={getData}
            getRowId={(row) => row.id}
            hasPagination
            hasSearch
            initialLayout="table"
            isEmpty={false}
            isLoading={loading}
            resultsPerPage={DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE}
            searchFieldLabel="Search collections"
            tableLayoutOptions={{
              columns,
              hasColumnResizing: true,
              hasSorting: true,
              renderDetailPanel,
            }}
            totalRows={filteredRowsCount}
          />
        )}
      </Box>
    </Box>
  );
}
