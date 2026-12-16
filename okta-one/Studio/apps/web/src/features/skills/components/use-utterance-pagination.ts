import { useCallback, useEffect, useState } from "react";
import type { PaginationProps } from "@okta/odyssey-react-mui";

export function useUtterancePagination(
  totalRows: number,
  initialPageSize: number,
) {
  const [pagination, setPagination] = useState({
    pageIndex: 1,
    pageSize: initialPageSize,
  });
  const maxPageIndex = Math.max(1, Math.ceil(totalRows / pagination.pageSize));
  const pageIndex = Math.min(pagination.pageIndex, maxPageIndex);

  useEffect(() => {
    setPagination((current) =>
      current.pageIndex > maxPageIndex
        ? { ...current, pageIndex: maxPageIndex }
        : current,
    );
  }, [maxPageIndex, pagination.pageIndex]);

  const onPaginationChange = useCallback<PaginationProps["onPaginationChange"]>(
    (next) => {
      setPagination((current) => {
        const pageSize = Number.isFinite(next.pageSize)
          ? Math.max(1, Math.trunc(next.pageSize))
          : current.pageSize;
        const pageIndex =
          pageSize !== current.pageSize
            ? 1
            : Number.isFinite(next.pageIndex)
              ? Math.max(1, Math.trunc(next.pageIndex))
              : current.pageIndex;
        return current.pageIndex === pageIndex && current.pageSize === pageSize
          ? current
          : { pageIndex, pageSize };
      });
    },
    [],
  );
  const resetPage = useCallback(() => {
    setPagination((current) =>
      current.pageIndex === 1 ? current : { ...current, pageIndex: 1 },
    );
  }, []);

  return {
    pageIndex,
    pageSize: pagination.pageSize,
    maxPageIndex,
    onPaginationChange,
    resetPage,
  };
}
