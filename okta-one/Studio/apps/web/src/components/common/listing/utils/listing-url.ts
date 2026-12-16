import type { DataFilter } from "@okta/odyssey-react-mui/labs";

import type { ListingFilterOption } from "../types";

export function applyUrlFilterValues(
  filters: DataFilter[] | undefined,
  searchParams: URLSearchParams,
) {
  if (!filters?.length) return filters;

  return filters.map((filter) => {
    const values = getUrlFilterValues(searchParams, filter.id);
    if (values.length === 0) return filter;

    return {
      ...filter,
      value: getFilterValueFromUrl(filter, values),
    } satisfies DataFilter;
  });
}

export function createListingFilterUrl(
  pathname: string,
  searchParams: URLSearchParams,
  filters: DataFilter[] | undefined,
  activeFilters: DataFilter[] | undefined,
) {
  const nextParams = new URLSearchParams(searchParams.toString());

  filters?.forEach((filter) => {
    const values = getActiveFilterValues(
      activeFilters?.find((activeFilter) => activeFilter.id === filter.id),
    );

    if (values.length === 0) {
      if (shouldPreserveUnresolvedUrlFilter(searchParams, filter)) {
        return;
      }

      nextParams.delete(filter.id);
      return;
    }

    nextParams.set(filter.id, values.join(","));
  });

  const queryString = nextParams.toString();
  return queryString ? `${pathname}?${queryString}` : pathname;
}

function shouldPreserveUnresolvedUrlFilter(
  searchParams: URLSearchParams,
  filter: DataFilter,
) {
  const urlValues = getUrlFilterValues(searchParams, filter.id);
  if (urlValues.length === 0) return false;

  return !filter.options?.length;
}

export function getFiltersOptionsKey(filters: DataFilter[] | undefined) {
  return JSON.stringify(
    filters?.map((filter) => ({
      id: filter.id,
      options: filter.options?.map((option) => option.value),
      variant: filter.variant,
    })) ?? [],
  );
}

export function getFiltersUrlKey(filters: DataFilter[] | undefined) {
  return JSON.stringify(
    filters?.map((filter) => ({
      id: filter.id,
      options: filter.options?.map((option) => option.value),
      value: getActiveFilterValues(filter),
      variant: filter.variant,
    })) ?? [],
  );
}

function getUrlFilterValues(searchParams: URLSearchParams, filterId: string) {
  return searchParams
    .getAll(filterId)
    .flatMap((value) => value.split(","))
    .map((value) => value.trim())
    .filter(Boolean);
}

function getFilterValueFromUrl(filter: DataFilter, values: string[]) {
  if (filter.variant === "multi-select") {
    return getMatchingOptions(filter.options, values);
  }

  if (filter.options?.length) {
    return getMatchingOptions(filter.options, values)[0]?.value;
  }

  return values[0];
}

function getMatchingOptions(
  options: ListingFilterOption[] | undefined,
  values: string[],
) {
  const selectedValues = new Set(values);
  return (options ?? []).filter((option) => selectedValues.has(option.value));
}

function getActiveFilterValues(filter: DataFilter | undefined) {
  if (!filter?.value) return [];

  if (Array.isArray(filter.value)) {
    return filter.value
      .map((value) =>
        typeof value === "object" && value && "value" in value
          ? value.value
          : value,
      )
      .map(String)
      .filter(Boolean);
  }

  return [String(filter.value)].filter(Boolean);
}
