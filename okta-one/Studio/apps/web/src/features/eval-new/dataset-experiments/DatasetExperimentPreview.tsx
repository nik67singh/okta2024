"use client";

import { useCallback } from "react";
import {
  Box,
  Button,
  EmptyState,
  Link,
  Paragraph,
} from "@okta/odyssey-react-mui";
import Tooltip from "@mui/material/Tooltip";
import { ListingDataViewTable } from "@/components/common/listing/organisms/ListingDataViewTable";
import {
  DismissibleCallout,
  DottedSpinner,
} from "@/components/common/feedback";
import type {
  EvalDataset,
  DatasetExperimentPreview,
} from "@/lib/studioApi/eval-datasets";
import { translate as t } from "@/locales/translator";
import { useDatasetRunState } from "../shared/useDatasetRunState";
import { RerunExperimentButton } from "../experiment-detail/RerunExperimentButton";
import { ExperimentResult } from "./ExperimentMetrics";
import { formatDate, detailText, datasetActiveEvalId } from "./detail-utils";
import {
  datasetStyles as styles,
  stickyActionsCell,
  stickyActionsHeadCell,
} from "./datasets.styles";
import { useClientNavigation } from "../shared/useClientNavigation";

const text = (key: string, values?: Record<string, string | number>) =>
  t(`studio.evalNew.preview.${key}`, values);

export function DatasetExperimentCount({ dataset }: { dataset: EvalDataset }) {
  const run = useDatasetRunState(dataset.id, datasetActiveEvalId(dataset));
  const runningLabel = text("running", { name: dataset.name || dataset.id });
  return (
    <Box sx={styles.inline}>
      <span>
        {dataset.experiment_count?.toLocaleString() ?? detailText("missing")}
      </span>
      {run.isLocked && (
        <Tooltip
          title={runningLabel}
          describeChild
        >
          <span
            tabIndex={0}
            role="status"
            aria-label={runningLabel}
          >
            <DottedSpinner />
          </span>
        </Tooltip>
      )}
    </Box>
  );
}

export function DatasetNewExperiment({
  dataset,
  canCreate,
}: {
  dataset: EvalDataset;
  canCreate: boolean;
}) {
  const navigate = useClientNavigation();
  const run = useDatasetRunState(dataset.id, datasetActiveEvalId(dataset));
  if (run.isLocked) {
    return (
      <Button
        label={run.isCancelling ? detailText("cancelling") : text("cancel")}
        variant="floatingAction"
        isDisabled={!run.canCancel || run.isCancelling}
        onClick={run.cancel}
      />
    );
  }
  return (
    <Button
      label={t("studio.evalNew.newExperiment")}
      ariaLabel={t("studio.evalNew.newExperimentFor", {
        name: dataset.name || dataset.id,
      })}
      variant="floating"
      isDisabled={!canCreate || run.isLocked}
      href={`/datasets/experiments/new?datasetId=${encodeURIComponent(dataset.id)}`}
      onClick={navigate}
    />
  );
}

export function DatasetExperimentPreviewTable({
  dataset,
  onRetry,
  isRefreshing,
}: {
  dataset: EvalDataset;
  onRetry: () => void;
  isRefreshing: boolean;
}) {
  const navigate = useClientNavigation();
  const run = useDatasetRunState(dataset.id, datasetActiveEvalId(dataset));
  const getData = useCallback(
    () => (dataset.experiments ?? []).slice(0, 5),
    [dataset.experiments],
  );
  const rows = dataset.experiments;
  const count = Math.min(rows?.length ?? 0, 5);
  const datasetPath = `/datasets/${encodeURIComponent(dataset.id)}/experiments`;
  const path = (row: DatasetExperimentPreview) =>
    `${datasetPath}/${encodeURIComponent(row.id!)}`;
  return (
    <section aria-label={text("label", { name: dataset.name || dataset.id })}>
      <Box sx={styles.preview}>
        {(run.query.isError || run.cancellation.isError) && (
          <DismissibleCallout
            severity="error"
            role="alert"
          >
            <Paragraph>
              {detailText(run.query.isError ? "statusError" : "cancelError")}
            </Paragraph>
            {run.query.isError && (
              <Button
                label={detailText("retry")}
                variant="secondary"
                isDisabled={run.query.isFetching}
                onClick={() => void run.query.refetch()}
              />
            )}
          </DismissibleCallout>
        )}
        {rows == null ? (
          <DismissibleCallout severity="info">
            <Paragraph>{text("unavailable")}</Paragraph>
            <Button
              label={detailText("retry")}
              variant="secondary"
              isDisabled={isRefreshing}
              onClick={onRetry}
            />
          </DismissibleCallout>
        ) : (
          <ListingDataViewTable<DatasetExperimentPreview>
            getData={getData}
            getRowId={(row) => row.eval_id}
            totalRows={count}
            isEmpty={count === 0}
            hasSearch={false}
            hasPagination={false}
            emptyPlaceholder={
              <Box sx={styles.previewEmpty}>
                <EmptyState
                  heading={detailText("experimentsEmpty")}
                  description={detailText("experimentsEmptyDescription")}
                />
              </Box>
            }
            tableLayoutOptions={{
              initialDensity: "compact",
              hasSorting: false,
              hasColumnResizing: true,
              columns: [
                {
                  id: "experiment",
                  header: detailText("experiment"),
                  size: 380,
                  grow: false,
                  Cell: ({ row }) => {
                    const original = row.original;
                    const label =
                      original.name?.trim() || original.id || original.eval_id;
                    return original.id ? (
                      <Link
                        href={path(original)}
                        onClick={navigate}
                      >
                        {label}
                      </Link>
                    ) : (
                      <span>{label}</span>
                    );
                  },
                },
                {
                  id: "status",
                  header: detailText("status"),
                  size: 200,
                  grow: true,
                  Cell: ({ row }) => {
                    const original = row.original;
                    const current =
                      run.evalId === original.eval_id
                        ? run.query.data
                        : undefined;
                    return (
                      <ExperimentResult
                        experiment={{
                          ...original,
                          id: original.id || original.eval_id,
                          status: current?.status ?? original.status,
                          completed: current?.completed ?? original.completed,
                          total: current?.total ?? original.total,
                        }}
                      />
                    );
                  },
                },
                {
                  id: "agents",
                  header: text("agents"),
                  size: 140,
                  grow: true,
                  Cell: ({ row }) => {
                    const total =
                      row.original.skill_ids?.length ??
                      row.original.skill_names?.length;
                    const label =
                      total == null
                        ? detailText("missing")
                        : detailText(total === 1 ? "oneAgent" : "agentCount", {
                            count: total,
                          });
                    return row.original.id && total != null && total > 0 ? (
                      <Link
                        href={path(row.original)}
                        onClick={navigate}
                      >
                        {label}
                      </Link>
                    ) : (
                      label
                    );
                  },
                },
                {
                  accessorKey: "created_at",
                  header: text("startedOn"),
                  size: 160,
                  grow: true,
                  Cell: ({ row }) => formatDate(row.original.created_at),
                },
                {
                  id: "actions",
                  header: detailText("actions"),
                  muiTableBodyCellProps: { sx: stickyActionsCell },
                  muiTableHeadCellProps: { sx: stickyActionsHeadCell },
                  size: 120,
                  grow: true,
                  Cell: ({ row }) => {
                    const active =
                      run.isLocked && run.evalId === row.original.eval_id;
                    return active ? (
                      run.canCancel ? (
                        <Button
                          label={
                            run.isCancelling
                              ? detailText("cancelling")
                              : text("cancel")
                          }
                          variant="floatingAction"
                          isDisabled={run.isCancelling}
                          onClick={run.cancel}
                        />
                      ) : null
                    ) : (
                      <RerunExperimentButton
                        evalId={row.original.eval_id}
                        datasetId={dataset.id}
                        sourceSkillIds={row.original.skill_ids}
                        isRunning={run.isLocked}
                        variant="floating"
                      />
                    );
                  },
                },
              ],
            }}
          />
        )}
        {(rows == null || (dataset.experiment_count ?? 0) > count) && (
          <Box sx={styles.previewFooter}>
            {rows != null && dataset.experiment_count != null && (
              <Paragraph>
                {text("latest", { count, total: dataset.experiment_count })}
              </Paragraph>
            )}
            <Link
              href={datasetPath}
              onClick={navigate}
            >
              {text("viewAll")}
            </Link>
          </Box>
        )}
      </Box>
    </section>
  );
}
