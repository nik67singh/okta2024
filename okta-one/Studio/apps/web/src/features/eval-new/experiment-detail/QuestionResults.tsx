"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import MuiBox from "@mui/material/Box";
import { DownloadIcon } from "@okta/odyssey-react-mui/icons";
import {
  Box,
  Button,
  Heading4,
  EmptyState,
  Paragraph,
  Status,
} from "@okta/odyssey-react-mui";
import type {
  DataGetDataType,
  DataViewProps,
} from "@okta/odyssey-react-mui/labs";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import { PlainTextTooltip } from "@/components/common/listing";
import { useCapabilityContext } from "@/providers/Capability";
import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { failures, hallucinationRate, resultsCsv } from "./results-utils";
import { resultText as t, percent } from "./translations";
import { sessionStyles as styles } from "./session.styles";
import { ResultError } from "./ResultFeedback";
import { QuestionDetailPanel } from "./QuestionDetailPanel";
import { QuestionDetailDrawer } from "./QuestionDetailDrawer";
import { questionStatus, meetsTarget } from "./diagnostic-model";
import { questionResultFilters } from "./question-result-filters";
import {
  filterQuestions,
  sortQuestions,
  emptyQuestionFilters,
  type QuestionFilters,
  type QuestionRow,
} from "./question-results-model";

function ScoreBadge({
  value,
  metric,
}: {
  value: number | null | undefined;
  metric: "correctness" | "hallucination";
}) {
  return value == null ? (
    t("missing")
  ) : (
    <Status
      label={percent(value)}
      severity={meetsTarget(value, metric) ? "success" : "error"}
    />
  );
}

export function QuestionResults({
  rows,
  sessionId,
  experimentName,
  evalType,
  filters,
  onFiltersChange,
}: {
  rows: ExperimentResultRow[];
  sessionId: string;
  experimentName?: string;
  evalType?: string | null;
  filters: QuestionFilters;
  onFiltersChange: (filters: QuestionFilters) => void;
}) {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const sort = useRef<DataGetDataType["sort"]>([]);
  const changePage = useCallback(
    ({ pageIndex, pageSize }: { pageIndex: number; pageSize: number }) => {
      setPage(pageIndex);
      setPageSize(pageSize);
    },
    [],
  );
  const [selected, setSelected] = useState<ExperimentResultRow | null>(null);
  const [exportError, setExportError] = useState(false);
  // The results export is for Super Admins only. Anything short of a loaded, error-free access
  // answer keeps it disabled, so it never enables for a moment while access is still unknown.
  const access = useCapabilityContext();
  const canDownload = access.isSuperAdmin && !access.isLoading && !access.error;
  const questionButtons = useRef(new Map<number, HTMLButtonElement>());
  const selectedIndex = useRef<number | undefined>(undefined);
  const headingRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    headingRef.current?.focus();
  }, []);
  useEffect(() => {
    if (selected !== null || selectedIndex.current == null) return;
    const frame = requestAnimationFrame(() => {
      questionButtons.current.get(selectedIndex.current!)?.focus();
    });
    return () => cancelAnimationFrame(frame);
  }, [selected]);
  const indexedRows = useMemo(
    () => rows.map((row, index) => ({ row, index })),
    [rows],
  );
  const filtered = useMemo(
    () => filterQuestions(indexedRows, filters),
    [indexedRows, filters],
  );
  const dataFilters = useMemo(
    () => questionResultFilters(rows, filters),
    [rows, filters],
  );
  const filtersRef = useRef(filters);
  filtersRef.current = filters;
  const currentPage = Math.min(
    page,
    Math.max(1, Math.ceil(filtered.length / pageSize)),
  );
  const getData = useCallback(
    (params: DataGetDataType) => {
      sort.current = params.sort;
      const next = { ...emptyQuestionFilters, search: params.search ?? "" };
      for (const filter of params.filters ?? []) {
        if (filter.id in next && filter.id !== "search") {
          next[filter.id as keyof Omit<QuestionFilters, "search">] =
            Array.isArray(filter.value)
              ? filter.value
                  .map((value) =>
                    typeof value === "string" ? value : value.value,
                  )
                  .filter((value): value is string => Boolean(value))
              : [];
        }
      }
      const filtersChanged = Object.keys(next).some((key) => {
        const id = key as keyof QuestionFilters;
        return id === "search"
          ? next.search !== filtersRef.current.search
          : next[id].join("\u0000") !== filtersRef.current[id].join("\u0000");
      });
      if (filtersChanged) {
        setPage(1);
        onFiltersChange(next);
      }
      const matching = sortQuestions(
        filterQuestions(indexedRows, next),
        params.sort,
      );
      const size = params.resultsPerPage ?? 10;
      const start = ((filtersChanged ? 1 : (params.page ?? 1)) - 1) * size;
      return matching.slice(start, start + size);
    },
    [indexedRows, onFiltersChange],
  );
  const tableLayoutOptions = useMemo<
    NonNullable<DataViewProps<QuestionRow>["tableLayoutOptions"]>
  >(
    () => ({
      hasSorting: true,
      hasColumnResizing: true,
      // Open a row to read the values the table cuts off to one line.
      renderDetailPanel: ({ row }) => (
        <QuestionDetailPanel row={row.original.row} />
      ),
      columns: [
        {
          accessorKey: "index",
          header: t("number"),
          size: 64,
          enableSorting: false,
          Cell: ({ row }) => row.original.index + 1,
        },
        {
          id: "status",
          accessorFn: (entry) => questionStatus(entry.row),
          header: t("status"),
          size: 120,
          Cell: ({ row }) => {
            const status = questionStatus(row.original.row);
            return (
              <Status
                label={t(status)}
                severity={
                  status === "success"
                    ? "success"
                    : status === "failed"
                      ? "error"
                      : "default"
                }
              />
            );
          },
        },
        {
          id: "question",
          accessorFn: (entry) => entry.row.question ?? null,
          header: t("question"),
          size: 300,
          enableSorting: true,
          grow: true,
          // Pinned to the left while the other columns scroll past (BTGAI-3538).
          muiTableHeadCellProps: { sx: styles.pinnedQuestionHead },
          muiTableBodyCellProps: { sx: styles.pinnedQuestionCell },
          Cell: ({ row }) => (
            <MuiBox
              component="button"
              type="button"
              sx={styles.questionLink}
              ref={(element: HTMLButtonElement | null) => {
                if (element)
                  questionButtons.current.set(row.original.index, element);
                else questionButtons.current.delete(row.original.index);
              }}
              onClick={() => {
                selectedIndex.current = row.original.index;
                setSelected(row.original.row);
              }}
            >
              {row.original.row.question || t("missing")}
            </MuiBox>
          ),
        },
        {
          id: "expected_skill",
          accessorFn: (entry) => entry.row.expected_skill ?? null,
          header: t("expectedActual"),
          size: 260,
          minSize: 160,
          enableSorting: false,
          Cell: ({ row }) => {
            const expected = row.original.row.expected_skill || t("missing");
            const actual =
              row.original.row.routed_skills?.join(", ") ||
              row.original.row.routed_skill ||
              t("missing");
            // One line with an ellipsis; the whole routing result is on hover. A wrong route is
            // marked by the colour alone: the Failure mode column and the row name it.
            return (
              <PlainTextTooltip text={`${expected} → ${actual}`}>
                {expected}
                {" → "}
                <Box
                  component="span"
                  sx={
                    row.original.row.match === false
                      ? styles.scoreFail
                      : undefined
                  }
                >
                  {actual}
                </Box>
              </PlainTextTooltip>
            );
          },
        },
        {
          id: "correctness_score",
          accessorFn: (entry) => entry.row.correctness_score ?? null,
          header: t("correctnessColumn"),
          size: 150,
          enableSorting: true,
          Cell: ({ row }) => (
            <ScoreBadge
              value={row.original.row.correctness_score}
              metric="correctness"
            />
          ),
        },
        {
          id: "hallucination_score",
          accessorFn: (entry) => entry.row.hallucination_score ?? null,
          header: t("hallucination"),
          size: 150,
          enableSorting: true,
          Cell: ({ row }) => (
            <ScoreBadge
              value={hallucinationRate(row.original.row.hallucination_score)}
              metric="hallucination"
            />
          ),
        },
        {
          id: "unsupported_claim_count",
          accessorFn: (entry) => entry.row.unsupported_claim_count ?? null,
          header: t("claimsColumn"),
          size: 110,
          enableSorting: true,
          Cell: ({ row }) =>
            row.original.row.unsupported_claim_count ?? t("missing"),
        },
        {
          id: "failures",
          header: t("failureMode"),
          size: 240,
          minSize: 140,
          enableSorting: false,
          Cell: ({ row }) => {
            const flags =
              failures(row.original.row)
                .map((key) => t(`questionFlag.${key}`))
                .join(" · ") || t("missing");
            return <PlainTextTooltip text={flags}>{flags}</PlainTextTooltip>;
          },
        },
        {
          id: "hitl",
          accessorFn: (entry) => entry.row.hitl_response ?? null,
          header: t("hitl"),
          size: 260,
          minSize: 140,
          enableSorting: false,
          // One line, like the question: the whole prompt is on hover, in the row's detail and in
          // the drawer. A run that did not pause shows a dash (BTGAI-3802).
          Cell: ({ row }) => {
            const prompt =
              row.original.row.hitl_response?.trim() || t("missing");
            return <PlainTextTooltip text={prompt}>{prompt}</PlainTextTooltip>;
          },
        },
      ],
    }),
    [],
  );
  const download = () => {
    setExportError(false);
    let url: string | undefined;
    try {
      url = URL.createObjectURL(
        new Blob(
          [
            resultsCsv(
              sortQuestions(filtered, sort.current).map(({ row }) => row),
            ),
          ],
          {
            type: "text/csv;charset=utf-8",
          },
        ),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = `experiment-${sessionId}-results.csv`;
      document.body.append(link);
      link.click();
      link.remove();
    } catch {
      setExportError(true);
    } finally {
      if (url) {
        const downloadUrl = url;
        setTimeout(() => URL.revokeObjectURL(downloadUrl), 0);
      }
    }
  };
  return (
    <Box sx={styles.panel}>
      <div
        ref={headingRef}
        tabIndex={-1}
      >
        <Heading4 component="h2">
          {t("questionResults")} ({filtered.length})
        </Heading4>
      </div>
      {exportError && (
        <ResultError
          label={t("exportError")}
          retry={download}
          busy={false}
        />
      )}
      <Box sx={styles.questionCriteria}>
        <Paragraph>{t("questionCriteria")}</Paragraph>
      </Box>
      <MuiBox
        component="section"
        aria-label={t("questionResults")}
        sx={styles.tableScroller}
      >
        <ListingDataViewTable<QuestionRow>
          getData={getData}
          getRowId={(row) => String(row.index)}
          totalRows={filtered.length}
          hasSearch
          searchFieldLabel={t("search")}
          searchDelayTime={300}
          hasFilters
          filters={dataFilters}
          additionalActionButton={
            <Button
              label={t("download")}
              startIcon={<DownloadIcon />}
              variant="secondary"
              onClick={download}
              isDisabled={!canDownload || !filtered.length}
            />
          }
          hasPagination
          resultsPerPage={pageSize}
          currentPage={currentPage}
          onPaginationChange={changePage}
          isEmpty={rows.length === 0}
          isNoResults={rows.length > 0 && filtered.length === 0}
          emptyPlaceholder={
            <EmptyState
              heading={t("emptyQuestions")}
              description={t("emptyQuestionsDescription")}
            />
          }
          noResultsPlaceholder={
            <EmptyState
              heading={t("emptyQuestions")}
              description={t("emptyQuestionsDescription")}
            />
          }
          tableLayoutOptions={tableLayoutOptions}
        />
      </MuiBox>
      <QuestionDetailDrawer
        index={selectedIndex.current ?? 0}
        row={selected}
        experimentName={experimentName}
        evalType={evalType}
        onClose={() => setSelected(null)}
      />
    </Box>
  );
}
