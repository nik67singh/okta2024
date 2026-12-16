"use client";

import { DismissibleCallout } from "@/components/common/feedback";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Box,
  Button,
  CircularProgress,
  Paragraph,
} from "@okta/odyssey-react-mui";
import { DetailPageTemplate } from "@/components/common/detail-page";
import { apiClient } from "@/lib/apiClient";
import { EVAL_STATUS } from "@/types/studio-status";
import { newExperimentText as text } from "./translations";
import { newExperimentStyles as styles } from "./NewExperiment.styles";
import { useClearFinishedExperiment } from "../shared/active-experiment-storage";

export function ExperimentRunDetails({
  evalId,
  datasetId,
}: {
  evalId: string;
  datasetId?: string;
}) {
  const query = apiClient.eval.useRunStatus(evalId);
  useClearFinishedExperiment(evalId, query.data?.status);
  const cache = useQueryClient();
  const cancellation = useMutation({
    mutationFn: () => apiClient.eval.cancelRun(evalId),
    onSuccess: async () => {
      await Promise.all([
        cache.invalidateQueries({
          queryKey: ["studio", "eval", "status", evalId],
        }),
        cache.invalidateQueries({ queryKey: ["studio", "eval", "datasets"] }),
        ...(datasetId
          ? [
              cache.invalidateQueries({
                queryKey: ["studio", "eval", "experiments", datasetId],
              }),
            ]
          : []),
      ]);
    },
  });
  const status = query.data?.status;
  const isRunning =
    !status ||
    ![
      EVAL_STATUS.completed,
      EVAL_STATUS.error,
      EVAL_STATUS.cancelled,
      "failed",
      "done",
    ].includes(status);
  const backPath = datasetId
    ? `/datasets/${encodeURIComponent(datasetId)}/experiments`
    : "/datasets";

  return (
    <DetailPageTemplate
      title={text.runTitle()}
      titleHeadingLevel={3}
      backLink={{ href: backPath, label: text.back() }}
    >
      {query.isError ? (
        <Box>
          <DismissibleCallout
            role="alert"
            severity="error"
            text={text.statusError()}
          />
          <Button
            label={text.retry()}
            variant="secondary"
            onClick={() => void query.refetch()}
          />
        </Box>
      ) : (
        <Box sx={styles.runDetails}>
          {isRunning && (
            <div aria-hidden="true">
              <CircularProgress ariaLabel={text.running()} />
            </div>
          )}
          {isRunning ? (
            <Box sx={styles.runNotice}>
              <DismissibleCallout
                role="status"
                severity="info"
                text={text.runningNotice()}
              />
              {cancellation.isError && (
                <DismissibleCallout
                  role="alert"
                  severity="error"
                  text={text.cancelError()}
                />
              )}
              {query.data?.permissions?.canCancel && (
                <Button
                  variant="tertiary"
                  label={
                    cancellation.isPending || cancellation.isSuccess
                      ? text.cancelling()
                      : text.cancelRun()
                  }
                  isDisabled={cancellation.isPending || cancellation.isSuccess}
                  onClick={() => cancellation.mutate()}
                />
              )}
            </Box>
          ) : (
            <DismissibleCallout
              role={
                status === EVAL_STATUS.error || status === "failed"
                  ? "alert"
                  : "status"
              }
              severity={
                status === EVAL_STATUS.error || status === "failed"
                  ? "error"
                  : "success"
              }
              text={
                status === EVAL_STATUS.completed || status === "done"
                  ? text.completed()
                  : status === EVAL_STATUS.error || status === "failed"
                    ? text.failed()
                    : text.cancelled()
              }
            />
          )}
          {query.data && query.data.total > 0 && (
            <Paragraph>
              {text.progress(query.data.completed, query.data.total)}
            </Paragraph>
          )}
        </Box>
      )}
    </DetailPageTemplate>
  );
}
