import { useCallback, useMemo, useState } from "react";
import { Box, Heading4, Paragraph } from "@okta/odyssey-react-mui";
import {
  DataView,
  type DataGetDataType,
  type DataTableColumn,
} from "@okta/odyssey-react-mui/labs";
import {
  buildDataSourceColumns,
  buildDataSourceRow,
  createOwnershipFilter,
  type RagResourceRow,
} from "../../data-dashboard/listing-config";
import { ragDashboardTranslations } from "../../data-dashboard/translations";
import type { RagDataSourceWire } from "../../data-dashboard";
import {
  applyClientSearchFilterSortPagination,
  createDataFilters,
  createDataViewColumns,
  type ListingSearchConfig,
} from "@/components/common/listing";
import { DismissibleCallout } from "@/components/common/feedback";
import { apiClient } from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import {
  DATA_SOURCES_LIST_QUERY_PARAMS,
  DEFAULT_CREATE_COLLECTION_PAGE_SIZE,
} from "../constants";
import { collectionTranslations as t } from "../translations";
import { dataSourcesSectionStyles as styles } from "./DataSourcesSection.styles";

const OWNERSHIP_FILTER_ID = "ownership";

type DataSourcesSectionProps = {
  // Opens the table on "My data sources". Creating a collection most often
  // means picking your own sources; editing starts with no filter so the
  // collection's existing sources are all in view.
  isMyDataSourcesDefault?: boolean;
  onSelectionChange: (selectedDataSourceIds: string[]) => void;
  selectedDataSourceIds: string[];
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function asDataSources(value: unknown): RagDataSourceWire[] {
  if (!Array.isArray(value)) return [];
  return value.filter(
    (item): item is RagDataSourceWire =>
      isRecord(item) &&
      typeof item.id === "string" &&
      typeof item.name === "string",
  );
}

function toRowSelection(ids: string[]): Record<string, boolean> {
  return Object.fromEntries(ids.map((id) => [id, true]));
}

function toSelectedIds(rowSelection: Record<string, boolean>): string[] {
  return Object.keys(rowSelection).filter((id) => rowSelection[id]);
}

export function DataSourcesSection({
  isMyDataSourcesDefault = false,
  onSelectionChange,
  selectedDataSourceIds,
}: DataSourcesSectionProps) {
  const [isLoadErrorDismissed, setIsLoadErrorDismissed] = useState(false);
  const dataSourcesQuery = apiClient.rag.useListDataSources(
    DATA_SOURCES_LIST_QUERY_PARAMS,
  );
  const {
    access,
    isLoading: isCapabilityLoading,
    owns,
  } = useCapabilityContext();
  // "My data sources" can't be applied until access has loaded once. Later
  // refreshes (the form refreshes it after creating a collection) keep the
  // previous access, so they must not put the table back into a loading state.
  const isWaitingForAccess = isCapabilityLoading && access === null;
  const rows = useMemo(
    () =>
      asDataSources(dataSourcesQuery.data).map((source) =>
        buildDataSourceRow(source),
      ),
    [dataSourcesQuery.data],
  );
  const [matchingRowCount, setMatchingRowCount] = useState(rows.length);

  // The same columns as the dashboard's Data sources tab, minus the row
  // actions and last sync time, with the name as plain text since there is no
  // details drawer here. Row selection comes from DataView itself.
  const listingColumns = useMemo(
    () => buildDataSourceColumns({ includeLastSync: false }),
    [],
  );
  const columns = useMemo(
    () =>
      createDataViewColumns(
        listingColumns,
      ) as unknown as DataTableColumn<RagResourceRow>[],
    [listingColumns],
  );
  // DataView owns the filter value after this initial seed.
  const filters = useMemo(
    () => [
      {
        ...createOwnershipFilter(
          OWNERSHIP_FILTER_ID,
          "udp_data_source",
          ragDashboardTranslations.common.myDataSources(),
          owns,
        ),
        value: isMyDataSourcesDefault ? "mine" : undefined,
      },
    ],
    [isMyDataSourcesDefault, owns],
  );
  const dataFilters = useMemo(() => createDataFilters(filters), [filters]);
  const search = useMemo<ListingSearchConfig<RagResourceRow>>(
    () => ({
      label: t.dataSources.search(),
      matcher: (row, value) =>
        [row.name, row.description, row.sourceType, row.status].some((field) =>
          field.toLowerCase().includes(value),
        ),
    }),
    [],
  );

  const getData = useCallback(
    ({
      filters: activeFilters,
      page = 1,
      resultsPerPage = DEFAULT_CREATE_COLLECTION_PAGE_SIZE,
      search: searchText,
      sort,
    }: DataGetDataType) => {
      const matchingRows = applyClientSearchFilterSortPagination({
        columns: listingColumns,
        filters,
        rows,
        runtimeFilters: activeFilters,
        search: searchText,
        searchConfig: search,
        shouldPaginate: false,
        sort,
      });
      setMatchingRowCount(matchingRows.length);

      const start = (page - 1) * resultsPerPage;
      return matchingRows.slice(start, start + resultsPerPage);
    },
    [filters, listingColumns, rows, search],
  );

  const rowSelection = useMemo(
    () => toRowSelection(selectedDataSourceIds),
    [selectedDataSourceIds],
  );
  const handleRowSelectionChange = useCallback(
    (nextRowSelection: Record<string, boolean>) =>
      onSelectionChange(toSelectedIds(nextRowSelection)),
    [onSelectionChange],
  );

  const dismissLoadError = useCallback(() => {
    setIsLoadErrorDismissed(true);
  }, []);

  return (
    <Box
      data-testid="data-sources-section"
      sx={styles.root}
    >
      <Box sx={styles.sectionHeader}>
        <Heading4>{t.dataSources.dataSourcesTitle(rows.length)}</Heading4>
        <Box sx={styles.description}>
          {t.dataSources.dataSourcesDescription()}
        </Box>
      </Box>
      {dataSourcesQuery.isError && !isLoadErrorDismissed ? (
        <DismissibleCallout
          closeLabel={t.dataSources.dismissError()}
          onClose={dismissLoadError}
          role="alert"
          severity="error"
          text={t.dataSources.error()}
        />
      ) : rows.length === 0 && !dataSourcesQuery.isLoading ? (
        <Paragraph>{t.dataSources.empty()}</Paragraph>
      ) : (
        <Box sx={styles.table}>
          <DataView<RagResourceRow>
            availableLayouts={["table"]}
            filters={dataFilters}
            getData={getData}
            getRowId={(row) => row.id}
            hasFilters
            hasPagination
            hasRowSelection
            hasSearch
            initialLayout="table"
            isEmpty={false}
            isLoading={dataSourcesQuery.isLoading || isWaitingForAccess}
            onRowSelectionChange={handleRowSelectionChange}
            resultsPerPage={DEFAULT_CREATE_COLLECTION_PAGE_SIZE}
            rowSelection={rowSelection}
            searchFieldLabel={search.label}
            tableLayoutOptions={{ columns, hasSorting: true }}
            totalRows={matchingRowCount}
          />
        </Box>
      )}
    </Box>
  );
}
