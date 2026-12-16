import type {
  DataFilter,
  DataRow,
  DataTableColumn,
} from "@okta/odyssey-react-mui/labs";

import { DEFAULT_LISTING_PAGE_SIZE } from "../constants";
import type {
  ListingColumn,
  ListingFilter,
  ListingTableConfig,
} from "../types";
import { formatDateTime } from "@/lib/format-date-time";

export function createDataViewColumns<TRow>(
  columns: ListingColumn<TRow>[],
): DataTableColumn<DataRow>[] {
  return columns.map((column) => {
    const isDisplayOnlyColumn = column.header === "";
    const sortLabel =
      !isDisplayOnlyColumn && column.enableSorting !== false
        ? column.sortLabel?.trim()
        : undefined;

    return {
      Cell: ({ row }: { row: { original: TRow } }) =>
        renderColumnCell(column, row.original),
      accessorFn: (row: TRow) => column.accessor?.(row) ?? "",
      accessorKey: column.id,
      enableColumnActions: false,
      enableColumnFilter: !isDisplayOnlyColumn,
      enableHiding: !isDisplayOnlyColumn,
      enableSorting: isDisplayOnlyColumn
        ? false
        : (column.enableSorting ?? true),
      grow: column.grow,
      hasTextWrapping: column.hasTextWrapping,
      header: sortLabel || column.header,
      Header: sortLabel ? () => column.header : undefined,
      id: column.id,
      maxSize: column.maxSize,
      minSize: column.minSize,
      muiTableBodyCellProps: isDisplayOnlyColumn
        ? {
            align: "right",
            sx: {
              inlineSize: column.width ?? column.size,
              maxInlineSize: column.maxSize,
              minInlineSize: column.minSize,
              paddingInline: 0,
            },
          }
        : column.align
          ? { align: column.align }
          : undefined,
      muiTableHeadCellProps: isDisplayOnlyColumn
        ? {
            align: "right",
            sx: {
              inlineSize: column.width ?? column.size,
              maxInlineSize: column.maxSize,
              minInlineSize: column.minSize,
              paddingInline: 0,
            },
          }
        : column.align
          ? { align: column.align }
          : undefined,
      size: column.width ?? column.size,
    };
  }) as DataTableColumn<DataRow>[];
}

export function createDataFilters<TRow>(filters?: ListingFilter<TRow>[]) {
  if (!filters?.length) return undefined;

  return filters.map(
    (filter) =>
      ({
        description: filter.description,
        id: filter.id,
        label: filter.label,
        options: filter.options,
        value: filter.value,
        variant: filter.variant,
      }) as DataFilter,
  );
}

export function resolveFilters<TRow>(
  filters: ListingTableConfig<TRow>["filters"],
  rows: TRow[],
) {
  return typeof filters === "function" ? filters(rows) : filters;
}

export function applyClientSearchFilterSortPagination<TRow>({
  columns,
  filters,
  page,
  resultsPerPage,
  rows,
  runtimeFilters,
  search,
  searchConfig,
  shouldFilter = true,
  shouldPaginate = true,
  shouldSort = true,
  sort,
}: {
  columns: ListingColumn<TRow>[];
  filters?: ListingFilter<TRow>[];
  page?: number;
  resultsPerPage?: number;
  rows: TRow[];
  runtimeFilters?: DataFilter[];
  search?: string;
  searchConfig?: ListingTableConfig<TRow>["search"];
  shouldFilter?: boolean;
  shouldPaginate?: boolean;
  shouldSort?: boolean;
  sort?: Array<{ desc?: boolean; id: string }>;
}) {
  let nextRows = [...rows];
  const normalizedSearch = normalizeSearchValue(search);

  if (shouldFilter && normalizedSearch) {
    nextRows = nextRows.filter((row) => {
      if (searchConfig?.matcher) {
        return searchConfig.matcher(row, normalizedSearch);
      }

      return getNameSearchColumns(columns).some((column) =>
        String(column.accessor?.(row) ?? "")
          .toLowerCase()
          .includes(normalizedSearch),
      );
    });
  }

  // Configured defaults apply only before the user has interacted with filters.
  // An explicit empty list means the user cleared them, so it must not fall back.
  const activeFilters =
    runtimeFilters ?? filters?.filter((filter) => hasFilterValue(filter.value));

  if (shouldFilter && activeFilters?.length) {
    nextRows = nextRows.filter((row) =>
      activeFilters.every((activeFilter) => {
        const configuredFilter = filters?.find(
          (filter) => filter.id === activeFilter.id,
        );
        const filterValue = normalizeFilterValue(activeFilter.value);

        if (!configuredFilter || filterValue === undefined) return true;

        if (configuredFilter.matcher) {
          return configuredFilter.matcher(row, filterValue);
        }

        const column = columns.find((item) => item.id === configuredFilter.id);
        const rowValue = String(column?.accessor?.(row) ?? "").toLowerCase();
        const selectedValues = Array.isArray(filterValue)
          ? filterValue
          : [filterValue];

        return selectedValues.some((value) => {
          const needle = String(value).toLowerCase();
          const shouldMatchExactly =
            configuredFilter.variant !== "text" &&
            Boolean(configuredFilter.options?.length);

          return shouldMatchExactly
            ? rowValue === needle
            : rowValue.includes(needle);
        });
      }),
    );
  }

  const activeSort = sort?.[0];
  if (shouldSort && activeSort) {
    const sortColumn = columns.find((column) => column.id === activeSort.id);
    if (sortColumn) {
      nextRows.sort((first, second) => {
        const firstValue = normalizeSortValue(sortColumn, first);
        const secondValue = normalizeSortValue(sortColumn, second);
        const result = compareValues(firstValue, secondValue);
        return activeSort.desc ? -result : result;
      });
    }
  }

  if (!shouldPaginate) return nextRows;

  const pageSize = resultsPerPage ?? DEFAULT_LISTING_PAGE_SIZE;
  const pageIndex = Math.max((page ?? 1) - 1, 0);
  const start = pageIndex * pageSize;

  return nextRows.slice(start, start + pageSize);
}

function renderColumnCell<TRow>(column: ListingColumn<TRow>, row: TRow) {
  if (column.renderCell) return column.renderCell(row);

  const value = column.accessor?.(row);
  if (value == null) return "";
  if (value instanceof Date) {
    // toISOString() throws a RangeError on an invalid Date, so check first.
    return Number.isNaN(value.getTime())
      ? ""
      : formatDateTime(value.toISOString(), "");
  }

  return String(value);
}

function getNameSearchColumns<TRow>(columns: ListingColumn<TRow>[]) {
  return columns.filter((column) => {
    const columnId = column.id.toLowerCase();
    const columnHeader = column.header.toLowerCase();

    return columnId === "name" || columnHeader.includes("name");
  });
}

function normalizeSearchValue(search: unknown) {
  return typeof search === "string" ? search.trim().toLowerCase() : "";
}

function hasFilterValue(value: unknown) {
  return Array.isArray(value) ? value.length > 0 : Boolean(value);
}

function normalizeFilterValue(value: unknown): string | string[] | undefined {
  if (!hasFilterValue(value)) return undefined;

  if (Array.isArray(value)) {
    return value.map((item) => {
      if (typeof item === "object" && item && "value" in item) {
        return String(item.value);
      }

      return String(item);
    });
  }

  return String(value);
}

function normalizeSortValue<TRow>(column: ListingColumn<TRow>, row: TRow) {
  const value = column.sortValue?.(row) ?? column.accessor?.(row);

  if (value instanceof Date) {
    const time = value.getTime();
    return Number.isNaN(time) ? null : time;
  }

  if (typeof value === "number" && Number.isNaN(value)) return null;

  return value;
}

export function compareValues(first: unknown, second: unknown) {
  if (first == null && second == null) return 0;
  if (first == null) return -1;
  if (second == null) return 1;

  if (typeof first === "number" && typeof second === "number") {
    return first - second;
  }

  return String(first).localeCompare(String(second));
}
