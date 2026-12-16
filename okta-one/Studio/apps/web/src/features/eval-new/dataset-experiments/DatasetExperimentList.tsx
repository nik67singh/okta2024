"use client";
import { DismissibleCallout } from "@/components/common/feedback";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import {
  Box,
  Button,
  EmptyState,
  Heading4,
  Link,
  Paragraph,
} from "@okta/odyssey-react-mui";
import type { DataGetDataType } from "@okta/odyssey-react-mui/labs";
import { apiClient } from "@/lib/apiClient";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import type { DatasetExperiment } from "@/lib/studioApi/eval-datasets";
import {
  experimentColumnSizes,
  experimentStyles,
  stickyActionsCell,
  stickyActionsHeadCell,
} from "./datasets.styles";
import { detailText as t, formatDate } from "./detail-utils";
import { DetailMissingValue } from "./DetailTableFeedback";
import { ExperimentMetrics, ExperimentResult } from "./ExperimentMetrics";
import { DatasetRunFeedback } from "./DatasetActiveRun";
import type { DatasetRunState } from "../shared/useDatasetRunState";
import { ExperimentConfigurationCell } from "./ExperimentConfigurationCell";
import { ExperimentDetailPanel } from "./ExperimentDetailPanel";
import { PlainTextTooltip } from "@/components/common/listing";
import { RerunExperimentButton } from "../experiment-detail/RerunExperimentButton";
import { useClientNavigation } from "../shared/useClientNavigation";
import {
  READY_CORRECTNESS_MIN,
  READY_HALLUCINATION_MAX,
  READY_ROUTING_MIN,
} from "@/features/test/eval-insights";

// A queued run has no results yet, exactly like a running one (BTGAI-3366).
const isLiveStatus = (status?: string | null) =>
  status === "running" || status === "queued";

export function DatasetExperimentList({
  datasetId,
  count,
  actions,
  isCreateDisabled = false,
  run,
  onCountChange,
}: {
  datasetId: string;
  count?: number | null;
  actions?: ReactNode | ((isLoading: boolean) => ReactNode);
  isCreateDisabled?: boolean;
  run?: DatasetRunState;
  onCountChange?: (datasetId: string, count: number | undefined) => void;
}) {
  const router = useRouter();
  const navigate = useClientNavigation();
  const query = apiClient.eval.useDatasetExperiments(datasetId, 0, 20, {
    isRunLive: run?.isLocked,
  });
  const loadedCount = query.data?.length;
  useEffect(() => {
    onCountChange?.(datasetId, loadedCount);
  }, [datasetId, loadedCount, onCountChange]);
  const [totalRows, setTotalRows] = useState(count ?? 0);
  const getData = useCallback(
    async (params: DataGetDataType) => {
      const search = (params.search ?? "").trim().toLowerCase();
      const matches = (query.data ?? []).filter(
        (row) =>
          !search ||
          [
            row.name,
            row.status,
            row.created_by,
            row.skill_names?.join(" "),
          ].some((value) => value?.toLowerCase().includes(search)),
      );
      setTotalRows(matches.length);
      const size = params.resultsPerPage ?? 5;
      const start = ((params.page ?? 1) - 1) * size;
      return matches.slice(start, start + size);
    },
    [query.data],
  );
  return (
    <Box sx={experimentStyles.root}>
      <Heading4>
        {t("experiments")}
        {loadedCount != null ? ` (${loadedCount})` : ""}
      </Heading4>
      <Box sx={experimentStyles.metricsDescription}>
        <Paragraph>
          {t("metricsDescription", {
            routing: READY_ROUTING_MIN * 100,
            correctness: READY_CORRECTNESS_MIN * 100,
            hallucination: READY_HALLUCINATION_MAX * 100,
          })}
        </Paragraph>
      </Box>
      {query.isError && (
        <DismissibleCallout
          severity="error"
          role="alert"
        >
          <Paragraph>{t("experimentsError")}</Paragraph>
          <Button
            variant="secondary"
            label={t("retry")}
            isDisabled={query.isFetching}
            onClick={() => void query.refetch()}
          />
        </DismissibleCallout>
      )}
      {query.isError && !query.data ? null : !query.isLoading &&
        !query.data?.length ? (
        <Box sx={experimentStyles.emptyState}>
          <EmptyState
            heading={t("experimentsEmpty")}
            description={t("experimentsEmptyDescription")}
            PrimaryCallToActionComponent={
              <Button
                label={t("newExperiment")}
                variant="primary"
                isDisabled={isCreateDisabled}
                onClick={() =>
                  router.push(
                    `/datasets/experiments/new?datasetId=${encodeURIComponent(datasetId)}`,
                  )
                }
              />
            }
          />
        </Box>
      ) : (
        <ListingDataViewTable<DatasetExperiment>
          isLoading={query.isLoading}
          isEmpty={false}
          getData={getData}
          getRowId={(row) => row.id}
          hasSearch
          searchFieldLabel={t("searchExperiments")}
          hasPagination
          resultsPerPage={5}
          totalRows={totalRows}
          isNoResults={!query.isLoading && totalRows === 0}
          noResultsPlaceholder={
            <Paragraph>{t("noMatchingExperiments")}</Paragraph>
          }
          additionalActionButton={
            typeof actions === "function" ? actions(query.isLoading) : actions
          }
          tableLayoutOptions={{
            // Open a row to read the values the table cuts off to one line.
            renderDetailPanel: ({ row }) => (
              <ExperimentDetailPanel experiment={row.original} />
            ),
            columns: [
              {
                accessorKey: "name",
                header: t("experiment"),
                ...experimentColumnSizes.name,
                Cell: ({ row }) =>
                  row.original.name ? (
                    <PlainTextTooltip text={row.original.name}>
                      {isLiveStatus(row.original.status) ? (
                        row.original.name
                      ) : (
                        <Link
                          onClick={navigate}
                          href={`/datasets/${encodeURIComponent(datasetId)}/experiments/${encodeURIComponent(row.original.id)}?${new URLSearchParams({ name: row.original.name }).toString()}`}
                        >
                          {row.original.name}
                        </Link>
                      )}
                    </PlainTextTooltip>
                  ) : (
                    <DetailMissingValue />
                  ),
              },
              {
                accessorKey: "description",
                header: t("description"),
                Cell: ({ row }) =>
                  row.original.description ? (
                    <PlainTextTooltip text={row.original.description}>
                      {row.original.description}
                    </PlainTextTooltip>
                  ) : (
                    <DetailMissingValue />
                  ),
              },
              {
                accessorKey: "status",
                header: t("status"),
                Cell: ({ row }) => (
                  <ExperimentResult
                    experiment={
                      run?.isLocked &&
                      run.query.data?.experiment_id === row.original.id
                        ? {
                            ...row.original,
                            status: run.query.data.status,
                            completed: run.query.data.completed,
                            total: run.query.data.total,
                          }
                        : row.original
                    }
                  />
                ),
              },
              {
                accessorKey: "start_time",
                header: t("created"),
                Cell: ({ row }) => {
                  const value = formatDate(row.original.start_time);
                  return value === t("missing") ? (
                    <DetailMissingValue />
                  ) : (
                    <PlainTextTooltip text={value}>{value}</PlainTextTooltip>
                  );
                },
              },
              {
                accessorKey: "created_by",
                header: t("runBy"),
                Cell: ({ row }) =>
                  row.original.created_by ? (
                    <PlainTextTooltip text={row.original.created_by}>
                      {row.original.created_by}
                    </PlainTextTooltip>
                  ) : (
                    <DetailMissingValue />
                  ),
              },
              {
                accessorKey: "eval_type",
                header: t("evaluationMetrics"),
                ...experimentColumnSizes.metrics,
                Cell: ({ row }) => (
                  <ExperimentConfigurationCell
                    experiment={row.original}
                    field="metrics"
                  />
                ),
              },
              {
                accessorKey: "skill_names",
                header: t("agents"),
                Cell: ({ row }) => (
                  <ExperimentConfigurationCell
                    experiment={row.original}
                    field="agents"
                    agentHref={`/datasets/${encodeURIComponent(datasetId)}/experiments/${encodeURIComponent(row.original.id)}${row.original.name ? `?${new URLSearchParams({ name: row.original.name }).toString()}` : ""}`}
                  />
                ),
              },
              ...(
                ["routing_accuracy", "correctness", "hallucination"] as const
              ).map((metric) => ({
                id: metric,
                header: t(metric === "routing_accuracy" ? "routing" : metric),
                Cell: ({ row }: { row: { original: DatasetExperiment } }) =>
                  isLiveStatus(row.original.status) ||
                  (run?.isLocked &&
                    run.query.data?.experiment_id === row.original.id) ? (
                    <DetailMissingValue />
                  ) : (
                    <ExperimentMetrics
                      experiment={row.original}
                      metric={metric}
                    />
                  ),
              })),
              {
                id: "actions",
                header: t("actions"),
                muiTableBodyCellProps: { sx: stickyActionsCell },
                muiTableHeadCellProps: { sx: stickyActionsHeadCell },
                Cell: ({ row }) =>
                  run?.isLocked &&
                  (row.original.eval_id === run.evalId ||
                    row.original.id === run.query.data?.experiment_id) ? (
                    <DatasetRunFeedback
                      run={run}
                      experimentId={row.original.id}
                      variant="action"
                    />
                  ) : (
                    <RerunExperimentButton
                      evalId={row.original.eval_id}
                      datasetId={datasetId}
                      sourceSkillIds={row.original.skill_ids}
                      isRunning={Boolean(run?.isLocked)}
                      variant="floating"
                    />
                  ),
              },
            ],
            hasSorting: false,
          }}
        />
      )}
    </Box>
  );
}
