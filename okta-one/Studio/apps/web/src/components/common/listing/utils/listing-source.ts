import type { ListingResolvedState, ListingTableConfig } from "../types";

export function useListingRowsState<TRow, TApiData>(
  config: ListingTableConfig<TRow, TApiData>,
): ListingResolvedState<TRow> {
  const { source } = config;

  if (source.type === "query") {
    const result = source.useList(source.options);

    return {
      error: result.error,
      isError: Boolean(result.isError),
      isLoading: Boolean(result.isLoading || result.isFetching),
      refresh: result.refetch,
      rows: result.data ? source.selectRows(result.data) : [],
    };
  }

  return {
    error: source.error,
    isError: Boolean(source.error),
    isLoading: Boolean(source.isLoading),
    refresh: source.onRefresh,
    rows: source.rows,
  };
}
