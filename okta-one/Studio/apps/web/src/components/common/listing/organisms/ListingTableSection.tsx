"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  type DataGetDataType,
  type DataRow,
} from "@okta/odyssey-react-mui/labs";

import { ListingEmptyState, ListingErrorState } from "../atoms/ListingState";
import { DEFAULT_LISTING_PAGE_SIZE } from "../constants";
import { ListingDataViewFrame } from "../molecules/ListingDataViewFrame";
import { listingTranslations } from "../translations";
import type { ListingResolvedState, ListingTableConfig } from "../types";
import {
  applyClientSearchFilterSortPagination,
  createDataFilters,
  createDataViewColumns,
  resolveFilters,
} from "../utils/listing-data";
import {
  applyUrlFilterValues,
  createListingFilterUrl,
  getFiltersOptionsKey,
  getFiltersUrlKey,
} from "../utils/listing-url";
import { useListingRowsState } from "../utils/listing-source";
import { ListingDataViewTable } from "./ListingDataViewTable";

export function ListingTableSection<TRow, TApiData>({
  config,
}: {
  config: ListingTableConfig<TRow, TApiData>;
}) {
  const state = useListingRowsState(config);

  return (
    <ResolvedListingTableSection
      config={config}
      state={state}
    />
  );
}

export function ResolvedListingTableSection<TRow, TApiData>({
  config,
  state,
}: {
  config: ListingTableConfig<TRow, TApiData>;
  state: ListingResolvedState<TRow>;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const pageSize = config.pagination?.pageSize ?? DEFAULT_LISTING_PAGE_SIZE;
  const [resolvedRowsCount, setResolvedRowsCount] = useState(state.rows.length);
  const lastSyncedUrlRef = useRef<string | null>(null);
  const skippedInitialFilterKeysRef = useRef(new Set<string>());
  const resolvedFilters = useMemo(
    () => resolveFilters(config.filters, state.rows),
    [config.filters, state.rows],
  );
  const columns = useMemo(
    () => createDataViewColumns(config.columns),
    [config.columns],
  );
  const filters = useMemo(
    () => createDataFilters(resolvedFilters),
    [resolvedFilters],
  );
  const searchParamsText = searchParams.toString();
  const urlSyncedFilters = useMemo(
    () => applyUrlFilterValues(filters, new URLSearchParams(searchParamsText)),
    [filters, searchParamsText],
  );
  const filtersUrlKey = useMemo(
    () => getFiltersUrlKey(urlSyncedFilters),
    [urlSyncedFilters],
  );
  const filtersOptionsKey = useMemo(
    () => getFiltersOptionsKey(urlSyncedFilters),
    [urlSyncedFilters],
  );

  const syncFiltersToUrl = useCallback(
    (activeFilters: DataGetDataType["filters"]) => {
      if (!skippedInitialFilterKeysRef.current.has(filtersUrlKey)) {
        skippedInitialFilterKeysRef.current.add(filtersUrlKey);
        return;
      }

      const nextUrl = createListingFilterUrl(
        pathname,
        new URLSearchParams(searchParamsText),
        filters,
        activeFilters,
      );
      const currentUrl = searchParamsText
        ? `${pathname}?${searchParamsText}`
        : pathname;

      if (lastSyncedUrlRef.current === nextUrl || currentUrl === nextUrl) {
        return;
      }

      lastSyncedUrlRef.current = nextUrl;
      router.replace(nextUrl, { scroll: false });
    },
    [filters, filtersUrlKey, pathname, router, searchParamsText],
  );

  const getData = useCallback(
    ({
      filters: activeFilters,
      page,
      resultsPerPage,
      search,
      sort,
    }: DataGetDataType) => {
      syncFiltersToUrl(activeFilters);

      const allMatchingRows = applyClientSearchFilterSortPagination({
        columns: config.columns,
        filters: resolvedFilters,
        rows: state.rows,
        runtimeFilters: activeFilters,
        search,
        searchConfig: config.search,
        shouldPaginate: false,
        sort,
      });

      setResolvedRowsCount(allMatchingRows.length);

      return applyClientSearchFilterSortPagination({
        columns: config.columns,
        filters: resolvedFilters,
        page,
        resultsPerPage: resultsPerPage ?? pageSize,
        rows: allMatchingRows,
        shouldFilter: false,
        shouldSort: false,
      }) as DataRow[];
    },
    [
      config.columns,
      config.search,
      pageSize,
      resolvedFilters,
      state.rows,
      syncFiltersToUrl,
    ],
  );

  if (state.isError) {
    return (
      <ListingErrorState
        error={state.error}
        refresh={state.refresh}
        state={config.errorState}
      />
    );
  }

  return (
    <ListingDataViewFrame
      sx={
        config.hasSelectionActions === false
          ? {
              "& > div > div:nth-of-type(2)": { display: "none" },
            }
          : undefined
      }
    >
      <ListingDataViewTable
        additionalActionButton={config.toolbarActions}
        bulkActionMenuItems={config.bulkActionMenuItems}
        emptyPlaceholder={
          <ListingEmptyState
            fallback={{
              description: listingTranslations.empty.defaultDescription(),
              title: listingTranslations.empty.defaultTitle(),
            }}
            state={config.emptyState}
          />
        }
        filters={urlSyncedFilters}
        getData={getData}
        getRowId={(row) => config.getRowId(row as TRow)}
        hasFilters={Boolean(urlSyncedFilters?.length)}
        hasPagination
        hasRowSelection={Boolean(config.selection) || config.hasRowSelection}
        hasSearch={Boolean(config.search)}
        initialRowSelection={config.selection?.initialSelectedRowIds}
        isEmpty={!state.isLoading && state.rows.length === 0}
        isLoading={state.isLoading}
        isRowSelectionDisabled={
          config.isRowSelectionDisabled
            ? (row) => config.isRowSelectionDisabled?.(row as TRow) ?? false
            : undefined
        }
        key={filtersOptionsKey}
        isPaginationMoreDisabled={resolvedRowsCount <= pageSize}
        noResultsPlaceholder={
          <ListingEmptyState
            fallback={{
              description: listingTranslations.noResults.defaultDescription(),
              title: listingTranslations.noResults.defaultTitle(),
            }}
            state={config.noResultsState}
          />
        }
        onRowSelectionChange={config.selection?.onChange}
        resultsPerPage={pageSize}
        rowSelection={config.selection?.selectedRowIds}
        searchFieldLabel={config.search?.label}
        tableLayoutOptions={{
          columns,
          hasSorting: true,
          initialDensity: config.density,
          renderDetailPanel: config.renderDetailPanel
            ? ({ row }) => {
                const panel = config.renderDetailPanel?.(row.original as TRow);
                // Keep the expand control available without mounting collapsed content.
                return panel ? <>{row.getIsExpanded() ? panel : null}</> : null;
              }
            : undefined,
          rowActionButtons: config.rowActionButtons
            ? (row) => (row ? config.rowActionButtons!(row as TRow) : <></>)
            : undefined,
          rowActionMenuItems: config.rowActionMenuItems
            ? (row) => config.rowActionMenuItems?.(row as TRow)
            : undefined,
        }}
        totalRows={resolvedRowsCount}
        {...config.pagination}
      />
    </ListingDataViewFrame>
  );
}
