"use client";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Box,
  Button,
  Link as OdysseyLink,
  Paragraph,
  Toast,
  ToastStack,
} from "@okta/odyssey-react-mui";
import {
  DismissibleCallout,
  SUCCESS_TOAST_AUTO_DISMISS_MS,
} from "@/components/common/feedback";
import { detailText as t } from "./detail-utils";
import { datasetStyles } from "./datasets.styles";
import { translate } from "@/locales/translator";
import {
  useDatasetRunState,
  type DatasetRunState,
} from "../shared/useDatasetRunState";
import type { EvalDataset } from "@/lib/studioApi/eval-datasets";
import { datasetActiveEvalId } from "./detail-utils";

export function DatasetRunNotices({ datasets }: { datasets: EvalDataset[] }) {
  const [expanded, setExpanded] = useState(false);
  const [visibleIds, setVisibleIds] = useState<Set<string>>(() => new Set());
  const id = useId();
  const onVisibilityChange = useCallback(
    (datasetId: string, visible: boolean) => {
      setVisibleIds((current) => {
        if (current.has(datasetId) === visible) return current;
        const next = new Set(current);
        if (visible) next.add(datasetId);
        else next.delete(datasetId);
        return next;
      });
    },
    [],
  );
  const visible = datasets.filter((dataset) => visibleIds.has(dataset.id));
  const remaining = Math.max(0, visible.length - 1);
  useEffect(() => {
    if (!remaining) setExpanded(false);
  }, [remaining]);
  return (
    <div hidden={visible.length === 0}>
      <DismissibleCallout
        severity="info"
        role="status"
      >
        <Box
          id={id}
          sx={datasetStyles.root}
        >
          {datasets.map((dataset) => (
            <DatasetRunNotice
              key={dataset.id}
              dataset={dataset}
              isGrouped
              hideInline={!expanded && dataset.id !== visible[0]?.id}
              onVisibilityChange={onVisibilityChange}
            />
          ))}
        </Box>
        {remaining > 0 && (
          <Box sx={datasetStyles.runNoticeToggle}>
            <Button
              variant="floating"
              ariaExpanded={expanded}
              ariaControls={id}
              label={translate(
                `studio.evalNew.run.${expanded ? "showLess" : "showMore"}`,
                { count: remaining },
              )}
              onClick={() => setExpanded((current) => !current)}
            />
          </Box>
        )}
      </DismissibleCallout>
    </div>
  );
}

export function DatasetRunNotice({
  dataset,
  hideInline = false,
  isGrouped = false,
  onVisibilityChange,
}: {
  dataset: EvalDataset;
  hideInline?: boolean;
  isGrouped?: boolean;
  onVisibilityChange?: (datasetId: string, visible: boolean) => void;
}) {
  const run = useDatasetRunState(dataset.id, datasetActiveEvalId(dataset));
  const observed = useRef<string | undefined>(undefined);
  const [notice, setNotice] = useState<{
    evalId: string;
    status: "completed" | "cancelled";
  }>();
  const status = run.query.data?.status;
  useEffect(() => {
    if (run.evalId && run.isLocked) observed.current = run.evalId;
    if (
      run.evalId &&
      observed.current === run.evalId &&
      (status === "completed" || status === "cancelled")
    ) {
      setNotice({ evalId: run.evalId, status });
      observed.current = undefined;
    }
  }, [run.evalId, run.isLocked, status]);
  const name = dataset.name || dataset.id;
  const hasInlineNotice = run.isLocked || notice?.status === "cancelled";
  useEffect(() => {
    onVisibilityChange?.(dataset.id, hasInlineNotice);
  }, [dataset.id, hasInlineNotice, onVisibilityChange]);
  useEffect(
    () => () => onVisibilityChange?.(dataset.id, false),
    [dataset.id, onVisibilityChange],
  );
  return (
    <>
      {hasInlineNotice && (
        <div hidden={hideInline}>
          <DatasetRunFeedback
            run={run}
            datasetName={name}
            datasetId={dataset.id}
            variant={isGrouped ? "inline" : "banner"}
          />
          {notice?.status === "cancelled" &&
            (isGrouped ? (
              <Box sx={datasetStyles.root}>
                <Paragraph>
                  {translate("studio.evalNew.run.cancelled", { name })}
                </Paragraph>
                <Button
                  variant="floating"
                  label={translate("studio.evalNew.run.closeStarted")}
                  onClick={() => setNotice(undefined)}
                />
              </Box>
            ) : (
              <DismissibleCallout
                severity="info"
                role="status"
                text={translate("studio.evalNew.run.cancelled", { name })}
                closeLabel={translate("studio.evalNew.run.closeStarted")}
                onClose={() => setNotice(undefined)}
              />
            ))}
        </div>
      )}
      {notice?.status === "completed" &&
        createPortal(
          <ToastStack>
            <Toast
              key={notice.evalId}
              isVisible
              severity="success"
              role="status"
              autoHideDuration={SUCCESS_TOAST_AUTO_DISMISS_MS}
              onHide={() => setNotice(undefined)}
              text={translate("studio.evalNew.run.completed", { name })}
            />
          </ToastStack>,
          document.body,
        )}
    </>
  );
}

type Props = {
  evalId: string;
  datasetId: string;
  datasetName?: string;
  variant?: "banner" | "row" | "action" | "observer" | "inline";
  onFinished?: (evalId: string) => void;
  experimentId?: string;
};

export function DatasetActiveRun(props: Props) {
  const { onFinished, evalId } = props;
  const run = useDatasetRunState(props.datasetId, props.evalId);
  useEffect(() => {
    if (!run.isLocked && run.query.data) onFinished?.(evalId);
  }, [run.isLocked, run.query.data, onFinished, evalId]);
  return (
    <DatasetRunFeedback
      run={run}
      {...props}
    />
  );
}

export function DatasetRunFeedback({
  run,
  datasetName,
  datasetId,
  variant = "banner",
  experimentId,
}: {
  run: DatasetRunState;
  datasetName?: string;
  datasetId?: string;
  variant?: Props["variant"];
  experimentId?: string;
}) {
  const router = useRouter();
  if (!run.isLocked || variant === "observer") return null;
  const data = run.query.data;
  const isBanner = variant === "banner" || variant === "inline";
  const cancel = run.canCancel ? (
    isBanner ? (
      run.isCancelling ? (
        <span>{t("cancelling")}</span>
      ) : (
        <OdysseyLink
          href="#"
          onClick={(event) => {
            event.preventDefault();
            run.cancel();
          }}
        >
          {translate("studio.evalNew.run.cancel")}
        </OdysseyLink>
      )
    ) : (
      <Button
        variant="floating"
        label={
          run.isCancelling
            ? t("cancelling")
            : translate("studio.evalNew.run.cancel")
        }
        isDisabled={run.isCancelling}
        onClick={run.cancel}
      />
    )
  ) : null;
  if (variant === "action")
    return data?.experiment_id === experimentId ? cancel : null;
  const hasProgress =
    data &&
    Number.isInteger(data.total) &&
    Number.isInteger(data.completed) &&
    data.total > 0 &&
    data.completed >= 0 &&
    data.completed <= data.total;
  if (variant === "row") {
    return (
      <Box sx={datasetStyles.runTable}>
        <table>
          <thead>
            <tr>
              <th scope="col">{translate("studio.evalNew.run.experiment")}</th>
              <th scope="col">{translate("studio.evalNew.run.progress")}</th>
              <th scope="col">{translate("studio.evalNew.run.actions")}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>{run.evalId}</td>
              <td>
                {data?.status === "queued"
                  ? t("queued")
                  : hasProgress
                    ? t("progress", {
                        completed: data.completed,
                        total: data.total,
                      })
                    : t("missing")}
              </td>
              <td>{cancel}</td>
            </tr>
          </tbody>
        </table>
        {(run.query.isError || run.cancellation.isError) && (
          <DismissibleCallout
            severity="error"
            role="alert"
            text={t(run.query.isError ? "statusError" : "cancelError")}
          />
        )}
        {run.query.isError && (
          <Button
            variant="secondary"
            label={t("retry")}
            onClick={() => void run.query.refetch()}
          />
        )}
      </Box>
    );
  }
  const messageTemplate = translate(
    `studio.evalNew.run.${run.isCancelling ? "cancelling" : "running"}`,
  );
  const [beforeName, afterName] = messageTemplate.split("{name}");
  const message =
    datasetName && datasetId ? (
      <>
        {beforeName}
        <Link
          href={`/datasets/${encodeURIComponent(datasetId)}/experiments`}
          prefetch
          onMouseEnter={() =>
            router.prefetch(
              `/datasets/${encodeURIComponent(datasetId)}/experiments`,
            )
          }
          onFocus={() =>
            router.prefetch(
              `/datasets/${encodeURIComponent(datasetId)}/experiments`,
            )
          }
          className="text-[var(--ods-blue-500)] underline"
        >
          {datasetName}
        </Link>
        {afterName}
      </>
    ) : datasetName ? (
      translate(
        `studio.evalNew.run.${run.isCancelling ? "cancelling" : "running"}`,
        { name: datasetName },
      )
    ) : (
      t("runningHint")
    );
  if (variant === "inline") {
    return (
      <Box sx={datasetStyles.root}>
        <Paragraph>{message}</Paragraph>
        <div>{cancel}</div>
        {(run.query.isError || run.cancellation.isError) && (
          <div role="alert">
            {t(run.query.isError ? "statusError" : "cancelError")}
          </div>
        )}
        {run.query.isError && (
          <Button
            variant="floating"
            label={t("retry")}
            onClick={() => void run.query.refetch()}
          />
        )}
      </Box>
    );
  }
  return (
    <Box sx={datasetStyles.root}>
      <DismissibleCallout
        severity="info"
        role="status"
      >
        <Paragraph>{message}</Paragraph>
        {cancel}
      </DismissibleCallout>
      {(run.query.isError || run.cancellation.isError) && (
        <DismissibleCallout
          severity="error"
          role="alert"
          text={t(run.query.isError ? "statusError" : "cancelError")}
        />
      )}
      {run.query.isError && (
        <Button
          variant="secondary"
          label={t("retry")}
          onClick={() => void run.query.refetch()}
        />
      )}
    </Box>
  );
}
