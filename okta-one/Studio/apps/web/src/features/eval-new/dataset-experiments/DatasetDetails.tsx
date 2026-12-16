"use client";
import {
  DismissibleCallout,
  SUCCESS_TOAST_AUTO_DISMISS_MS,
} from "@/components/common/feedback";
import { useCallback, useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Box, Button, Toast, ToastStack } from "@okta/odyssey-react-mui";
import { usePathname, useRouter } from "next/navigation";
import { apiClient, type EvalDataset } from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import { DetailPageTemplate } from "@/components/common/detail-page";
import { DatasetExperimentList } from "./DatasetExperimentList";
import { DatasetQuestions } from "./DatasetQuestions";
import { DatasetRunFeedback } from "./DatasetActiveRun";
import { detailText as t, formatDate } from "./detail-utils";
import { useExperimentHistoryDownload } from "./useExperimentHistoryDownload";
import { UploadDatasetDialog } from "./UploadDatasetDialog";
import { datasetStyles, datasetDetailStyles } from "./datasets.styles";
import { useDatasetRunState } from "../shared/useDatasetRunState";
import {
  STARTED_EXPERIMENT_KEY,
  type StartedExperiment,
} from "../new-experiment/useStartExperiment";
import { translate } from "@/locales/translator";

const DESCRIPTION_PREVIEW_LENGTH = 200;

function DatasetDescription({ description }: { description: string }) {
  const [isExpanded, setIsExpanded] = useState(false);
  const shouldTruncate = description.length > DESCRIPTION_PREVIEW_LENGTH;
  const preview = shouldTruncate
    ? `${description.slice(0, DESCRIPTION_PREVIEW_LENGTH).trimEnd()}…`
    : description;

  return (
    <Box
      component="span"
      sx={datasetDetailStyles.description}
    >
      {isExpanded ? description : preview}
      {shouldTruncate && (
        <Box
          component="span"
          sx={datasetDetailStyles.descriptionToggle}
        >
          <button
            type="button"
            aria-expanded={isExpanded}
            onClick={() => setIsExpanded((current) => !current)}
          >
            {t(isExpanded ? "viewLessDescription" : "viewMoreDescription")}
          </button>
        </Box>
      )}
    </Box>
  );
}

// The tab badges show the real count, as the heading under them does. A badge caps at 99 unless
// told otherwise, which showed "100+" above a heading that read 240 (BTGAI-3771).
const TAB_COUNT_MAX = 99_999;

export function DatasetDetails({
  datasetId,
  tab,
}: {
  datasetId: string;
  tab: "experiments" | "questions";
}) {
  const router = useRouter();
  const pathname = usePathname();
  const pathTab = pathname?.split("/").at(-1);
  const activeTab =
    pathTab === "questions" || pathTab === "experiments" ? pathTab : tab;
  const queryClient = useQueryClient();
  const [started, setStarted] = useState(() => {
    const value = queryClient.getQueryData<StartedExperiment>(
      STARTED_EXPERIMENT_KEY,
    );
    return value?.dataset.id === datasetId ? value : undefined;
  });
  useEffect(() => {
    if (
      started &&
      queryClient.getQueryData<StartedExperiment>(STARTED_EXPERIMENT_KEY)
        ?.evalId === started.evalId
    ) {
      queryClient.removeQueries({
        queryKey: STARTED_EXPERIMENT_KEY,
        exact: true,
      });
    }
  }, [queryClient, started]);
  const access = useCapabilityContext();
  const accessReady = !access.isLoading && !access.error;
  const canUpload = accessReady && access.canUsePolicy("dataset:upload");
  const canCreateExperiment =
    accessReady && access.canUsePolicy("eval_run:run");
  const [uploadOpen, setUploadOpen] = useState(false);
  const query = apiClient.eval.useListDatasets(
    { all: true },
    {
      refetchInterval: (state) =>
        state.state.data?.some((row) => row.active_run) ? 5_000 : false,
    },
  );
  const dataset = query.data?.find((row) => row.id === datasetId);
  const [loadedExperiments, setLoadedExperiments] = useState<{
    datasetId: string;
    count: number | undefined;
  }>();
  const updateExperimentCount = useCallback(
    (id: string, count: number | undefined) => {
      setLoadedExperiments((previous) =>
        previous?.datasetId === id && previous.count === count
          ? previous
          : { datasetId: id, count },
      );
    },
    [],
  );
  const experimentCount =
    loadedExperiments?.datasetId === datasetId
      ? loadedExperiments.count
      : undefined;
  const run = useDatasetRunState(datasetId, dataset?.active_run?.eval_id);
  const isRunLocked = run.isLocked;
  const download = useExperimentHistoryDownload(datasetId);
  const backLink = { href: "/datasets", label: t("back") };
  if (query.isLoading) {
    return (
      <Box sx={datasetDetailStyles.tabs}>
        <DetailPageTemplate
          title={t("title")}
          titleHeadingLevel={3}
          backLink={backLink}
          transparentHeader
          isLoading
          loadingLabel={t("loadingDataset")}
          tabsLabel={t("tabs")}
          tabBasePath={`/datasets/${encodeURIComponent(datasetId)}`}
          tabs={[
            { id: "experiments", label: t("experiments"), content: null },
            { id: "questions", label: t("questions"), content: null },
          ]}
        />
      </Box>
    );
  }
  if (query.isError || !dataset) {
    return (
      <DetailPageTemplate
        title={t("title")}
        backLink={backLink}
      >
        {query.isError ? (
          <>
            <DismissibleCallout
              severity="error"
              role="alert"
              text={t("loadError")}
            />
            <Button
              variant="secondary"
              label={t("retry")}
              onClick={() => void query.refetch()}
            />
          </>
        ) : (
          <DismissibleCallout
            severity="warning"
            text={t("notFound")}
          />
        )}
      </DetailPageTemplate>
    );
  }
  const newExperimentAction = (
    <Button
      variant="primary"
      label={t("newExperiment")}
      isDisabled={!canCreateExperiment || isRunLocked}
      onClick={() =>
        router.push(
          `/datasets/experiments/new?datasetId=${encodeURIComponent(datasetId)}`,
        )
      }
    />
  );
  return (
    <Box sx={datasetDetailStyles.tabs}>
      {started?.dataset.id === datasetId && (
        <ToastStack>
          <Toast
            key={started.evalId}
            autoHideDuration={SUCCESS_TOAST_AUTO_DISMISS_MS}
            isVisible
            severity="success"
            role="status"
            onHide={() => setStarted(undefined)}
            text={translate("studio.evalNew.run.started", {
              name: started.dataset.name || t("missing"),
            })}
          />
        </ToastStack>
      )}
      <DetailPageTemplate
        title={dataset.name || t("missing")}
        titleHeadingLevel={3}
        transparentHeader
        description={
          dataset.description ? (
            <DatasetDescription description={dataset.description} />
          ) : undefined
        }
        descriptionBeforeMetadata
        backLink={backLink}
        metadata={
          <Box
            component="p"
            sx={datasetDetailStyles.metadata}
          >
            <span>
              {t("uploader")} {dataset.uploaded_by || t("missing")}
            </span>
            <span>{formatDate(dataset.uploaded_at || dataset.created_at)}</span>
            <span>
              {t("questionCount", {
                count: dataset.example_count ?? t("missing"),
              })}
            </span>
          </Box>
        }
        notice={
          download.isDownloading || download.hasError || run.isLocked ? (
            <Box sx={datasetStyles.root}>
              {download.isDownloading && (
                <div role="status">
                  {t("exportProgress", { count: download.count })}
                </div>
              )}
              {download.hasError && (
                <DismissibleCallout
                  severity="error"
                  role="alert"
                  text={t("historyDownloadError")}
                />
              )}
              {run.isLocked && (
                <DatasetRunFeedback
                  run={run}
                  datasetName={dataset.name || t("missing")}
                />
              )}
            </Box>
          ) : undefined
        }
        activeTabId={activeTab}
        onTabChange={(nextTab) => {
          if (nextTab !== "experiments" && nextTab !== "questions") return;
          window.history.pushState(
            null,
            "",
            `/datasets/${encodeURIComponent(datasetId)}/${nextTab}${window.location.search}`,
          );
        }}
        tabsLabel={t("tabs")}
        contentVariant="unframed"
        tabs={[
          {
            id: "experiments",
            label: t("experiments"),
            notificationCount: experimentCount,
            notificationCountMax: TAB_COUNT_MAX,
            content:
              activeTab === "experiments" ? (
                <DatasetExperimentList
                  datasetId={datasetId}
                  run={run}
                  onCountChange={updateExperimentCount}
                  count={experimentCount}
                  isCreateDisabled={!canCreateExperiment || isRunLocked}
                  actions={(isLoading) => (
                    <>
                      <Button
                        variant="secondary"
                        label={t(
                          download.isDownloading
                            ? "historyDownloading"
                            : "download",
                        )}
                        isDisabled={isLoading || download.isDownloading}
                        onClick={() => void download.download()}
                      />
                      {newExperimentAction}
                    </>
                  )}
                />
              ) : null,
          },
          {
            id: "questions",
            label: t("questions"),
            notificationCount: dataset.example_count ?? undefined,
            notificationCountMax: TAB_COUNT_MAX,
            content:
              activeTab === "questions" ? (
                <>
                  <DatasetQuestions
                    datasetId={datasetId}
                    newExperimentAction={newExperimentAction}
                    canUpload={canUpload}
                    onUpload={() => setUploadOpen(true)}
                  />
                  {uploadOpen && (
                    <UploadDatasetDialog
                      canUpload={canUpload}
                      onClose={() => setUploadOpen(false)}
                      onUploaded={(uploaded) => {
                        queryClient.setQueriesData<EvalDataset[]>(
                          { queryKey: ["studio", "eval", "datasets"] },
                          (previous) => [
                            uploaded,
                            ...(previous ?? []).filter(
                              (row) => row.id !== uploaded.id,
                            ),
                          ],
                        );
                        void queryClient.invalidateQueries({
                          queryKey: ["studio", "eval", "datasets"],
                        });
                        setUploadOpen(false);
                        router.push(
                          `/datasets/${encodeURIComponent(uploaded.id)}/questions`,
                        );
                      }}
                    />
                  )}
                </>
              ) : null,
          },
        ]}
      />
    </Box>
  );
}
