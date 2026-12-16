import { useCallback, useMemo, useState } from "react";
import type { DataFilter } from "@okta/odyssey-react-mui/labs";
import { DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE } from "../create-expert-agent-new/constants";
import { useUtterancePagination } from "../use-utterance-pagination";
import {
  getRowSeverity,
  type UtteranceCollisionMatches,
} from "./collision-matches";
import { editExpertAgentNewTranslations as t } from "./translations";

type SeverityFilter = "high" | "medium" | "low" | "none";
const SEVERITY_FILTER_ID = "severity";
const SEVERITY_FILTER_OPTIONS: Array<{ label: string; value: SeverityFilter }> =
  [
    { label: t.filters.high(), value: "high" },
    { label: t.filters.medium(), value: "medium" },
    { label: t.filters.low(), value: "low" },
    { label: t.filters.noneFound(), value: "none" },
  ];

export function useUtteranceTableControls<TRow extends { utterance: string }>(
  rows: readonly TRow[],
  collisionMatches: UtteranceCollisionMatches,
  enableSeverityFilter = true,
) {
  const [search, setSearch] = useState("");
  const [severityFilter, setSeverityFilter] = useState<SeverityFilter>();
  const filteredRows = useMemo(() => {
    const normalizedSearch = search.trim().toLowerCase();
    return rows.filter((row) => {
      const key = row.utterance.trim().toLowerCase();
      const hasCollisionResult = Object.hasOwn(collisionMatches, key);
      const severity = getRowSeverity(
        hasCollisionResult ? collisionMatches[key] : [],
      );
      return (
        row.utterance.toLowerCase().includes(normalizedSearch) &&
        (!enableSeverityFilter ||
          severityFilter === undefined ||
          (severityFilter === "none"
            ? hasCollisionResult && !severity
            : severity === severityFilter))
      );
    });
  }, [collisionMatches, enableSeverityFilter, rows, search, severityFilter]);
  const { pageIndex, pageSize, maxPageIndex, onPaginationChange, resetPage } =
    useUtterancePagination(
      filteredRows.length,
      DEFAULT_CREATE_EXPERT_AGENT_PAGE_SIZE,
    );
  const visibleRows = useMemo(() => {
    const start = (pageIndex - 1) * pageSize;
    return filteredRows.slice(start, start + pageSize);
  }, [filteredRows, pageIndex, pageSize]);
  const filters = useMemo<DataFilter[]>(
    () =>
      enableSeverityFilter
        ? [
            {
              id: SEVERITY_FILTER_ID,
              label: t.filters.severity(),
              options: SEVERITY_FILTER_OPTIONS,
              value: severityFilter,
              variant: "select",
            },
          ]
        : [],
    [enableSeverityFilter, severityFilter],
  );
  const handleFiltersChange = useCallback(
    (nextFilters: DataFilter[]) => {
      const nextSeverity = nextFilters.find(
        (filter) => filter.id === SEVERITY_FILTER_ID,
      )?.value;
      const nextValue = SEVERITY_FILTER_OPTIONS.find(
        (option) => option.value === nextSeverity,
      )?.value;
      if (nextValue === severityFilter) return;
      setSeverityFilter(nextValue);
      resetPage();
    },
    [resetPage, severityFilter],
  );
  const handleSearchChange = useCallback(
    (value: string) => {
      if (value === search) return;
      setSearch(value);
      resetPage();
    },
    [resetPage, search],
  );

  return {
    search,
    filters,
    handleFiltersChange,
    handleSearchChange,
    filteredRows,
    visibleRows,
    pageIndex,
    pageSize,
    maxPageIndex,
    onPaginationChange,
  };
}
