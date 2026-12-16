"use client";

import { useEffect, useRef, useState } from "react";
import { Box, Paragraph, Tabs } from "@okta/odyssey-react-mui";
import { InformationCircleIcon } from "@okta/odyssey-react-mui/icons";
import { RerunExperimentButton } from "./RerunExperimentButton";
import { DetailPageTemplate } from "@/components/common/detail-page";
import {
  DismissibleCallout,
  LoadingSkeleton,
  TableSkeleton,
} from "@/components/common/feedback";
import { apiClient } from "@/lib/apiClient";
import { agentPerformance, hallucinationRate } from "./results-utils";
import { PlainTextTooltip } from "@/components/common/listing/atoms/PlainTextTooltip";
import { meetsTarget, type QuestionSelection } from "./diagnostic-model";
import { PerformanceTable, FailureTable } from "./ResultDiagnostics";
import { QuestionResults } from "./QuestionResults";
import {
  emptyQuestionFilters,
  filtersForSelection,
} from "./question-results-model";
import { ResultError, ResultLoading } from "./ResultFeedback";
import { resultText as t, percent, resultCount } from "./translations";
import { sessionStyles as styles } from "./session.styles";
import {
  isTerminalRun,
  useStoredExperiment,
  useClearFinishedExperiment,
} from "../shared/active-experiment-storage";

export function SessionExperimentDetail({
  sessionId,
  datasetId,
  name,
}: {
  sessionId: string;
  datasetId?: string;
  name?: string;
}) {
  const [tab, setTab] = useState("eval-diagnostics");
  const [innerTab, setInnerTab] = useState("agent-performance");
  const [questionFilters, setQuestionFilters] = useState(emptyQuestionFilters);
  const showQuestions = (selection: QuestionSelection) => {
    setQuestionFilters(filtersForSelection(selection));
    setTab("question-results");
  };
  const metadata = apiClient.eval.useExperimentMetadata(sessionId, datasetId);
  const stored = useStoredExperiment(datasetId ?? "");
  const backendEvalId = metadata.data?.eval_id;
  const evalId =
    backendEvalId ||
    (!isTerminalRun(metadata.data?.status ?? undefined)
      ? stored?.evalId
      : undefined);
  const run = apiClient.eval.useRunStatus(
    evalId ?? "",
    Boolean(evalId),
    sessionId,
  );
  const verifiedStatus =
    run.data && (backendEvalId || run.data.experiment_id === sessionId)
      ? run.data.status
      : undefined;
  const status = verifiedStatus ?? metadata.data?.status ?? undefined;
  const isRunning = Boolean(status && !isTerminalRun(status));
  const isCancelling = status === "cancelling";
  useClearFinishedExperiment(
    verifiedStatus ? (evalId ?? "") : "",
    verifiedStatus,
  );
  const summary = apiClient.eval.useExperimentMetrics(
    sessionId,
    isRunning && !evalId,
  );
  const details = apiClient.eval.useExperimentDetails(
    sessionId,
    isRunning && !evalId,
  );
  const wasRunning = useRef(false);
  const refreshedTerminal = useRef<string | undefined>(undefined);
  const { refetch: refreshSummary } = summary;
  const { refetch: refreshDetails } = details;
  const { refetch: refreshMetadata } = metadata;
  useEffect(() => {
    const key = `${sessionId}:${evalId ?? "legacy"}`;
    if (
      isTerminalRun(status) &&
      refreshedTerminal.current !== key &&
      (verifiedStatus || wasRunning.current)
    ) {
      refreshedTerminal.current = key;
      void refreshSummary();
      void refreshDetails();
      void refreshMetadata();
    }
    wasRunning.current = isRunning;
  }, [
    sessionId,
    evalId,
    status,
    verifiedStatus,
    isRunning,
    refreshSummary,
    refreshDetails,
    refreshMetadata,
  ]);
  const rows = details.data?.runs ?? [];
  const pool =
    details.data?.routing_pool ??
    summary.data?.routing_pool ??
    metadata.data?.skill_names;
  const usedAgents = agentPerformance(rows, []);
  const errors = rows.filter((row) => Boolean(row.error)).length;
  const backPath = datasetId
    ? `/datasets/${encodeURIComponent(datasetId)}/experiments`
    : "/datasets";
  const metricItems = [
    {
      label: t("questions"),
      value: summary.data?.total_runs?.toLocaleString() ?? t("missing"),
      hint: usedAgents.length
        ? t("across", { agents: resultCount("agents", usedAgents.length) })
        : t("poolUnavailable"),
      hintTooltip: pool?.length ? pool.join(", ") : undefined,
    },
    {
      label: t("routing"),
      value: percent(summary.data?.metrics.routing_accuracy),
      score: summary.data?.metrics.routing_accuracy,
      metric: "routing" as const,
      hint: t("routingHint"),
    },
    {
      label: t("correctness"),
      value: percent(summary.data?.metrics.correctness),
      score: summary.data?.metrics.correctness,
      metric: "correctness" as const,
      hint: t("correctnessHint"),
    },
    {
      label: t("hallucination"),
      value: percent(hallucinationRate(summary.data?.metrics.hallucination)),
      score: hallucinationRate(summary.data?.metrics.hallucination),
      metric: "hallucination" as const,
      hint: t("hallucinationHint"),
    },
  ];
  const metricSection = (
    <section aria-label={t("metrics")}>
      {summary.isError && (
        <ResultError
          label={t("metricsError")}
          retry={() => void summary.refetch()}
          busy={summary.isFetching}
        />
      )}
      <Box sx={styles.metrics}>
        {metricItems.map((metric) => {
          const hintContent = isRunning
            ? t("provisionalMetric", { criteria: metric.hint })
            : metric.hint;
          return (
            <Box
              key={metric.label}
              sx={styles.metric}
            >
              <p>{metric.label}</p>
              <Box sx={styles.metricValue}>
                {summary.isLoading ? (
                  <LoadingSkeleton
                    label={t("loadingMetric", { metric: metric.label })}
                    announce={false}
                    width="60%"
                    height={28}
                  />
                ) : (
                  <Box
                    component="p"
                    sx={
                      !isRunning && metric.score != null && metric.metric
                        ? meetsTarget(metric.score, metric.metric)
                          ? styles.scorePass
                          : styles.scoreFail
                        : undefined
                    }
                  >
                    <strong>{metric.value}</strong>
                  </Box>
                )}
              </Box>
              <Box
                component="p"
                sx={styles.metricHint}
              >
                {metric.hintTooltip ? (
                  <Box sx={styles.metricHintWithInfo}>
                    {hintContent}
                    <PlainTextTooltip text={metric.hintTooltip}>
                      <span aria-label={t("configuredAgents")}>
                        <InformationCircleIcon aria-hidden="true" />
                      </span>
                    </PlainTextTooltip>
                  </Box>
                ) : (
                  hintContent
                )}
              </Box>
            </Box>
          );
        })}
      </Box>
    </section>
  );
  const resultSection = details.isLoading ? (
    <TableSkeleton
      label={t("loadingResults")}
      rows={6}
      columns={tab === "question-results" ? 8 : 6}
    />
  ) : details.isError ? (
    <ResultError
      label={t("resultsError")}
      retry={() => void details.refetch()}
      busy={details.isFetching}
    />
  ) : !rows.length ? (
    <DismissibleCallout
      severity="info"
      role="status"
      text={t("emptyResults")}
    />
  ) : tab === "question-results" ? (
    <QuestionResults
      key={sessionId}
      rows={rows}
      sessionId={sessionId}
      experimentName={metadata.data?.name || name}
      evalType={details.data?.eval_type}
      filters={questionFilters}
      onFiltersChange={setQuestionFilters}
    />
  ) : (
    <Box sx={styles.diagnostics}>
      <Tabs
        ariaLabel={t("performanceTabs")}
        value={innerTab}
        onChange={(_, value) => setInnerTab(String(value))}
        tabs={[
          {
            value: "agent-performance",
            label: t("agentPerformance"),
            notificationCount: usedAgents.length,
            children: (
              <PerformanceTable
                rows={rows}
                pool={[]}
                onSelect={showQuestions}
              />
            ),
          },
          {
            value: "failure-modes",
            label: t("failureModes"),
            children: (
              <FailureTable
                rows={rows}
                onSelect={showQuestions}
              />
            ),
          },
        ]}
      />
    </Box>
  );
  const content = (
    <Box sx={styles.content}>
      {errors > 0 && (
        <DismissibleCallout
          severity="warning"
          text={t("executionWarning", { count: errors })}
          linkText={t("viewErrorDetails")}
          onLinkClick={() => showQuestions({ failure: "system" })}
        />
      )}
      {summary.data?.total_runs != null &&
        rows.length > 0 &&
        rows.length < summary.data.total_runs && (
          <DismissibleCallout
            severity="info"
            text={t("partial", {
              count: rows.length,
              total: summary.data.total_runs,
            })}
          />
        )}
      {metricSection}
      {resultSection}
    </Box>
  );
  return (
    <Box sx={styles.root}>
      <DetailPageTemplate
        title={metadata.data?.name || name || t("title")}
        transparentHeader
        backLink={{ href: backPath, label: t("back") }}
        metadata={
          metadata.isLoading && datasetId ? (
            <LoadingSkeleton
              label={t("loadingMetadata")}
              width="60%"
              announce={false}
            />
          ) : (
            t("metadata", {
              user: metadata.data?.created_by || t("missing"),
              agents: resultCount("agents", pool?.length),
              questions: resultCount("questions", summary.data?.total_runs),
            })
          )
        }
        notice={
          <>
            {run.isError && evalId && (
              <ResultError
                label={t("statusError")}
                retry={() => void run.refetch()}
                busy={run.isFetching}
              />
            )}
            {metadata.isError && (
              <ResultError
                label={t("metadataError")}
                retry={() => void metadata.refetch()}
                busy={metadata.isFetching}
              />
            )}
            {isRunning && isCancelling && (
              <DismissibleCallout severity="info">
                <ResultLoading label={t("cancelling")} />
              </DismissibleCallout>
            )}
            {isRunning && !isCancelling && (
              <DismissibleCallout severity="info">
                <ResultLoading
                  label={t(status === "queued" ? "queued" : "running")}
                />
                <Paragraph>{t("continues")}</Paragraph>
              </DismissibleCallout>
            )}
          </>
        }
        secondaryAction={
          <RerunExperimentButton
            evalId={metadata.data?.eval_id}
            datasetId={datasetId}
            sourceSkillIds={metadata.data?.skill_ids}
            isRunning={isRunning}
          />
        }
        contentVariant="unframed"
        tabsLabel={t("tabs")}
        activeTabId={tab}
        onTabChange={setTab}
        tabs={[
          { id: "eval-diagnostics", label: t("diagnostics"), content },
          { id: "question-results", label: t("questionResults"), content },
        ]}
      />
    </Box>
  );
}
