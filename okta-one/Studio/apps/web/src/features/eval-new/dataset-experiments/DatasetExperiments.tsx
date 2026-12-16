"use client";

import { useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Box, Button, Toast, ToastStack } from "@okta/odyssey-react-mui";
import { AddIcon } from "@okta/odyssey-react-mui/icons";
import Link from "next/link";
import {
  DismissibleCallout,
  SUCCESS_TOAST_AUTO_DISMISS_MS,
} from "@/components/common/feedback";
import { ListingPageTemplate } from "@/components/common/listing";
import { PlainTextTooltip } from "@/components/common/listing/atoms/PlainTextTooltip";
import type { ListingColumn } from "@/components/common/listing";
import {
  apiClient,
  type EvalDataset,
  type UploadedDataset,
} from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import { ConnectOktaResources } from "@/features/connections/components/connect-okta-resources";
import { MINE_FILTER_VALUE } from "@/features/eval-new/shared/filter-values";
import { translate as t } from "@/locales/translator";
import { UploadDatasetDialog } from "./UploadDatasetDialog";
import { DatasetRunNotices } from "./DatasetActiveRun";
import { datasetStyles } from "./datasets.styles";
import {
  DatasetExperimentCount,
  DatasetExperimentPreviewTable,
  DatasetNewExperiment,
} from "./DatasetExperimentPreview";
import { formatDateTime, getDateTime } from "@/lib/format-date-time";

const timestamp = (value: string | null | undefined) =>
  getDateTime(value) ?? undefined;

const columnLabels = {
  name: {
    header: t("studio.evalNew.preview.datasetExperiment"),
    sortLabel: t("studio.evalNew.sortLabels.name"),
  },
  experiments: {
    header: t("studio.evalNew.preview.experiments"),
    sortLabel: t("studio.evalNew.preview.sortExperiments"),
  },
  lastRun: {
    header: t("studio.evalNew.preview.lastRun"),
    sortLabel: t("studio.evalNew.preview.sortLastRun"),
  },
  runBy: {
    header: t("studio.evalNew.preview.runBy"),
    sortLabel: t("studio.evalNew.preview.sortRunBy"),
  },
  questions: {
    header: t("studio.evalNew.columns.questions"),
    sortLabel: t("studio.evalNew.sortLabels.questions"),
  },
  uploadedBy: {
    header: t("studio.evalNew.columns.uploadedBy"),
    sortLabel: t("studio.evalNew.sortLabels.uploadedBy"),
  },
  uploadedOn: {
    header: t("studio.evalNew.columns.uploadedOn"),
    sortLabel: t("studio.evalNew.sortLabels.uploadedOn"),
  },
};

export function DatasetExperiments() {
  const queryClient = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const query = apiClient.eval.useListDatasets(
    { all: true },
    {
      staleTime: 30_000,
      structuralSharing: true,
    },
  );
  const access = useCapabilityContext();
  const accessReady = !access.isLoading && !access.error;
  const canUpload = accessReady && access.canUsePolicy("dataset:upload");
  const canCreateExperiment =
    accessReady && access.canUsePolicy("eval_run:run");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploaded, setUploaded] = useState<UploadedDataset>();
  const [resetPending, setResetPending] = useState(false);
  const [tableVersion, setTableVersion] = useState(0);
  useEffect(() => {
    if (resetPending && !params.has("uploadedBy")) {
      setResetPending(false);
      setTableVersion((version) => version + 1);
    }
  }, [params, resetPending]);
  const missing = t("studio.evalNew.missing");
  const dateLabel = (value: string | null | undefined) =>
    formatDateTime(value, missing);
  const values = {
    name: (row: EvalDataset) => row.name,
    experiments: (row: EvalDataset) => row.experiment_count,
    lastRun: (row: EvalDataset) => timestamp(row.last_run_at),
    runBy: (row: EvalDataset) => row.last_run_by,
    questions: (row: EvalDataset) => row.example_count,
    uploadedBy: (row: EvalDataset) => row.uploaded_by,
    uploadedOn: (row: EvalDataset) => timestamp(row.uploaded_at),
  };
  const columns: ListingColumn<EvalDataset>[] = (
    [
      "name",
      "questions",
      "experiments",
      "lastRun",
      "runBy",
      "uploadedBy",
      "uploadedOn",
    ] as const
  ).map((id) => ({
    id,
    minSize: id === "name" ? 240 : 140,
    width: id === "name" ? 260 : 140,
    grow: id === "name" ? 1 : false,
    header: columnLabels[id].header,
    sortLabel: columnLabels[id].sortLabel,
    accessor: values[id],
    sortValue: values[id],
    renderCell: (row) => {
      if (id === "experiments") return <DatasetExperimentCount dataset={row} />;
      const value =
        id === "uploadedOn"
          ? dateLabel(row.uploaded_at)
          : id === "lastRun"
            ? dateLabel(row.last_run_at)
            : String(values[id](row) ?? missing);
      return (
        <Box sx={datasetStyles.cell}>
          <PlainTextTooltip
            text={value}
            placement="bottom"
          >
            {id === "name" ? (
              <Link
                href={`/datasets/${encodeURIComponent(row.id)}/experiments`}
                prefetch
                onMouseEnter={() =>
                  router.prefetch(
                    `/datasets/${encodeURIComponent(row.id)}/experiments`,
                  )
                }
                onFocus={() =>
                  router.prefetch(
                    `/datasets/${encodeURIComponent(row.id)}/experiments`,
                  )
                }
              >
                {value}
              </Link>
            ) : (
              <span>{value}</span>
            )}
          </PlainTextTooltip>
          {id === "name" && row.description?.trim() && (
            <Box sx={datasetStyles.description}>
              <PlainTextTooltip text={row.description}>
                {row.description}
              </PlainTextTooltip>
            </Box>
          )}
        </Box>
      );
    },
  }));
  const rows = useMemo(
    () =>
      [...(query.data ?? [])].sort(
        (a, b) =>
          Number(b.id === uploaded?.id) - Number(a.id === uploaded?.id) ||
          (timestamp(b.uploaded_at) ?? 0) - (timestamp(a.uploaded_at) ?? 0),
      ),
    [query.data, uploaded?.id],
  );

  const notices = (
    <Box sx={datasetStyles.root}>
      <DatasetRunNotices datasets={query.data ?? []} />
      {uploaded && (
        <ToastStack>
          <Toast
            key={uploaded.id}
            autoHideDuration={SUCCESS_TOAST_AUTO_DISMISS_MS}
            isVisible
            severity="success"
            role="status"
            onHide={() => setUploaded(undefined)}
            text={t("studio.evalNew.upload.completed", {
              name: uploaded.name,
              count: uploaded.example_count,
            })}
          />
        </ToastStack>
      )}
      {query.isError && query.data && (
        <DismissibleCallout
          severity="error"
          role="alert"
        >
          {t("studio.evalNew.upload.refreshFailed")}
          <Button
            label={t("studio.evalNew.datasetDetail.retry")}
            variant="secondary"
            isDisabled={query.isFetching}
            onClick={() => void query.refetch()}
          />
        </DismissibleCallout>
      )}
    </Box>
  );
  return (
    <>
      <Box sx={datasetStyles.page}>
        <ListingPageTemplate<EvalDataset, EvalDataset[]>
          key={tableVersion}
          title={t("studio.evalNew.datasets")}
          description={t("studio.evalNew.description")}
          isFullWidth
          notice={notices}
          {...{
            columns,
            source: {
              type: "data",
              rows,
              isLoading: query.isLoading,
              error: query.isError && !query.data ? query.error : undefined,
              onRefresh: query.refetch,
            },
            getRowId: (row) => row.id,
            renderDetailPanel: (row) => (
              <DatasetExperimentPreviewTable
                dataset={row}
                onRetry={() => void query.refetch()}
                isRefreshing={query.isFetching}
              />
            ),
            rowActionButtons: (row) =>
              row ? (
                <DatasetNewExperiment
                  dataset={row}
                  canCreate={canCreateExperiment}
                />
              ) : (
                <Button
                  label={t("studio.evalNew.newExperiment")}
                  variant="floating"
                  isDisabled
                />
              ),
            search: {
              label: t("studio.evalNew.search"),
              matcher: (row, search) =>
                [row.name, row.description].some((value) =>
                  value?.toLowerCase().includes(search.trim().toLowerCase()),
                ),
            },
            filters: [
              {
                id: "runBy",
                label: columnLabels.runBy.header,
                variant: "select",
                options: access.access?.email
                  ? [
                      {
                        value: MINE_FILTER_VALUE,
                        label: t("studio.evalNew.filters.myRuns"),
                      },
                    ]
                  : [],
                matcher: (row, value) =>
                  value === MINE_FILTER_VALUE
                    ? Boolean(row.my_latest_experiment)
                    : row.last_run_by === value,
              },
              {
                id: "uploadedBy",
                label: t("studio.evalNew.columns.uploadedBy"),
                variant: "select",
                options: access.access?.email
                  ? [
                      {
                        value: MINE_FILTER_VALUE,
                        label: t("studio.evalNew.filters.myDatasets"),
                      },
                    ]
                  : [],
                matcher: (row, value) =>
                  value === MINE_FILTER_VALUE
                    ? Boolean(access.access?.email) &&
                      row.uploaded_by?.toLowerCase() ===
                        access.access?.email.toLowerCase()
                    : row.uploaded_by === value,
              },
            ],
            pagination: { pageSize: 10 },
            emptyState: {
              title: t("studio.evalNew.empty.title"),
              description: t("studio.evalNew.empty.description"),
            },
            noResultsState: {
              title: t("studio.evalNew.noResults.title"),
              description: t("studio.evalNew.noResults.description"),
            },
            errorState: {
              title: t("studio.evalNew.error.title"),
              description: t("studio.evalNew.error.description"),
            },
            toolbarActions: (
              <Box sx={datasetStyles.toolbar}>
                {/* Opening Datasets connects Dex, so experiments and Play
                    already have a session. Not while the upload dialog is
                    open: the redirect would discard the file and fields. */}
                <ConnectOktaResources autoConnect={!uploadOpen} />
                <Button
                  label={t("studio.evalNew.upload.title")}
                  variant="secondary"
                  isDisabled={!canUpload}
                  onClick={() => {
                    if (canUpload) setUploadOpen(true);
                  }}
                />
                <Button
                  label={t("studio.evalNew.newExperiment")}
                  variant="primary"
                  startIcon={<AddIcon />}
                  isDisabled={!canCreateExperiment}
                  onClick={() => router.push("/datasets/experiments/new")}
                />
              </Box>
            ),
          }}
        />
      </Box>
      {uploadOpen && (
        <UploadDatasetDialog
          canUpload={canUpload}
          onClose={() => setUploadOpen(false)}
          onUploaded={(dataset) => {
            queryClient.setQueriesData<EvalDataset[]>(
              { queryKey: ["studio", "eval", "datasets"] },
              (previous) => [
                { ...dataset },
                ...(previous ?? []).filter((row) => row.id !== dataset.id),
              ],
            );
            void queryClient.invalidateQueries({
              queryKey: ["studio", "eval", "datasets"],
            });
            const next = new URLSearchParams(params.toString());
            next.delete("uploadedBy");
            next.delete("experiments");
            router.replace(next.size ? `${pathname}?${next}` : pathname, {
              scroll: false,
            });
            setResetPending(true);
            setUploadOpen(false);
            setUploaded(dataset);
          }}
        />
      )}
    </>
  );
}
