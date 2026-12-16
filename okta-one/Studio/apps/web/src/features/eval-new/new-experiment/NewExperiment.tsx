"use client";

import { DismissibleCallout } from "@/components/common/feedback";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  Box,
  Button,
  CircularProgress,
  Select,
  Paragraph,
  Subordinate,
  TextField,
} from "@okta/odyssey-react-mui";
import { DetailPageTemplate } from "@/components/common/detail-page";
import { apiClient, type EvalDataset } from "@/lib/apiClient";
import { EVAL_METHOD_VALUES, type EvalMethod } from "@/types/studio-status";
import { useCapabilityContext } from "@/providers/Capability";
import { newExperimentText as text } from "./translations";
import { newExperimentStyles as styles } from "./NewExperiment.styles";
import { AgentPicker, type AgentSelection } from "./AgentPicker";
import {
  matchExpectedAgents,
  uncoveredExpectedNames,
} from "./agent-selection-utils";
import { DatasetSelection } from "./DatasetSelection";
import { useStartExperiment } from "./useStartExperiment";
import {
  ConnectOktaResources,
  type ConnectOktaResourcesHandle,
} from "@/features/connections/components/connect-okta-resources";
import { useDatasetRunState } from "../shared/useDatasetRunState";
import { detailText as detail } from "../dataset-experiments/detail-utils";
import { useClientNavigation } from "../shared/useClientNavigation";
import { LoadingSkeleton } from "@/components/common/feedback";

const DATASETS_PATH = "/datasets";

export function NewExperiment() {
  const params = useSearchParams();
  const datasetId = params.get("datasetId") || undefined;
  const rerunEvalId = params.get("rerunEvalId") || undefined;
  return (
    <NewExperimentForm
      key={`${datasetId ?? ""}:${rerunEvalId ?? ""}`}
      datasetId={datasetId}
      rerunEvalId={rerunEvalId}
    />
  );
}

function NewExperimentForm({
  datasetId,
  rerunEvalId,
}: {
  datasetId?: string;
  rerunEvalId?: string;
}) {
  const connectRef = useRef<ConnectOktaResourcesHandle>(null);
  const cancelPath = datasetId
    ? `/datasets/${encodeURIComponent(datasetId)}/experiments`
    : DATASETS_PATH;
  const navigate = useClientNavigation();
  const configuration = apiClient.eval.useExperimentConfiguration(rerunEvalId);
  const [selectedMethod, setMethod] = useState<EvalMethod | "">();
  const method =
    selectedMethod ??
    (rerunEvalId
      ? EVAL_METHOD_VALUES.find(
          (value) => value === configuration.data?.eval_type,
        )
      : undefined) ??
    "";
  const [editedDescription, setDescription] = useState<string>();
  const description =
    editedDescription ??
    (rerunEvalId ? configuration.data?.description : undefined) ??
    "";
  const [dataset, setDataset] = useState<EvalDataset>();
  const chosenDatasetId = useRef<string | undefined>(undefined);
  const changeDataset = useCallback((next: EvalDataset | undefined) => {
    if (next?.id !== chosenDatasetId.current) {
      chosenDatasetId.current = next?.id;
      setAgentSelection(undefined);
    }
    setDataset(next);
  }, []);
  const {
    start,
    isStarting,
    error: startError,
    dismissError,
  } = useStartExperiment();
  const [isAgentPickerOpen, setAgentPickerOpen] = useState(false);
  // Agents the dataset names are selected for the user as a starting point (BTGAI-3472). Any edit
  // in the form or the drawer replaces them, and choosing a different dataset clears the edit, so
  // the user is never held to the suggestion.
  const [editedAgents, setAgentSelection] = useState<AgentSelection>();
  const skillList = apiClient.skills.useList({ enabled: !rerunEvalId });
  // Connecting is a top-level redirect back to this URL. That keeps the
  // datasetId/rerunEvalId prefill but loses anything chosen on the form, so
  // auto-connect only while the form is untouched. Flipping this off also
  // cancels a session check still in flight.
  const hasEdits =
    selectedMethod !== undefined ||
    editedDescription !== undefined ||
    editedAgents !== undefined ||
    (dataset !== undefined && dataset.id !== datasetId);
  useEffect(() => {
    // The session expired after the page loaded: show Connect again instead
    // of a stale "Connected".
    if (startError === "connection") connectRef.current?.markDisconnected();
  }, [startError]);
  const access = useCapabilityContext();
  const datasets = apiClient.eval.useListDatasets(
    { all: true },
    { refetchInterval: 5_000 },
  );
  const selectedId =
    (rerunEvalId
      ? configuration.data?.dataset_id
      : (dataset?.id ?? datasetId)) ?? undefined;
  const selectedDataset = datasets.data?.find((row) => row.id === selectedId);
  // The coworker skills follow from the dataset, so they are offered only once one is resolved:
  // chosen in the form, or fixed by the URL or a rerun.
  const hasDataset = rerunEvalId ? Boolean(selectedDataset) : Boolean(dataset);
  const expected = apiClient.eval.useExpectedSkills(
    rerunEvalId ? undefined : selectedId,
  );
  const expectedNames = useMemo(
    () => expected.data?.skill_names ?? [],
    [expected.data],
  );
  const { matched: suggestedAgents } = useMemo(
    () => matchExpectedAgents(expectedNames, skillList.data ?? []),
    [expectedNames, skillList.data],
  );
  const hasEdited = editedAgents !== undefined;
  const agentSelection: AgentSelection = hasEdited
    ? editedAgents
    : {
        agents: rerunEvalId
          ? (configuration.data?.skill_ids ?? []).map((id, index) => ({
              skill_id: id,
              skill_name: configuration.data?.skill_names?.[index] || id,
            }))
          : suggestedAgents,
        allActive: false,
      };
  // The names and the skills list both feed the suggestion; until they arrive the agents block
  // would read as "nothing found", so it shows a skeleton instead.
  const isLookingUpAgents =
    !rerunEvalId && Boolean(expected.isLoading || skillList.isLoading);
  const missingAgents = rerunEvalId
    ? []
    : uncoveredExpectedNames(expectedNames, agentSelection.agents);
  const run = useDatasetRunState(
    selectedId ?? "",
    selectedDataset?.active_run?.eval_id,
  );
  const hasActiveRun = run.isLocked;
  // Mirrors eval_rerun's decision order in eval_routes.py: reusing another user's persisted
  // skill_ids is gated on owning at least one of them (super admin bypasses), in addition to
  // the eval_run:run policy floor. A fresh (non-rerun) creation has no source eval to own, so
  // this only applies when rerunEvalId is set.
  const ownsSource =
    !rerunEvalId ||
    access.isSuperAdmin ||
    (configuration.data?.skill_ids?.some((id) => access.owns("skill", id)) ??
      false);
  const canCreate =
    !access.isLoading &&
    !access.error &&
    access.canUsePolicy("eval_run:run") &&
    ownsSource;
  const availableMethods = EVAL_METHOD_VALUES.filter(
    (value) =>
      value !== "full_quality" ||
      Boolean(
        rerunEvalId &&
        configuration.data?.eval_type === "full_quality" &&
        access.isSuperAdmin,
      ),
  );
  const hasAgents =
    agentSelection.allActive || agentSelection.agents.length > 0;
  const configurationUnavailable = Boolean(
    rerunEvalId &&
    (configuration.isError ||
      !configuration.data?.skill_ids?.length ||
      !configuration.data?.eval_type ||
      configuration.data?.dataset_id !== datasetId ||
      !selectedDataset ||
      !EVAL_METHOD_VALUES.some(
        (value) => value === configuration.data?.eval_type,
      )),
  );
  const canStart = Boolean(
    canCreate &&
    !datasets.isLoading &&
    !datasets.isError &&
    !hasActiveRun &&
    hasAgents &&
    availableMethods.some((value) => value === method) &&
    (rerunEvalId
      ? !configurationUnavailable && !configuration.isPending
      : dataset),
  );
  const startExperiment = async () => {
    const targetDataset = rerunEvalId ? selectedDataset : dataset;
    if (!canStart || !targetDataset || !method || isStarting) return;
    await start(targetDataset, method, agentSelection, undefined, description);
  };
  return (
    <DetailPageTemplate
      title={text.title()}
      titleHeadingLevel={3}
      description={
        <span className="text-muted-foreground">{text.description()}</span>
      }
      backLink={
        isStarting ? undefined : { href: DATASETS_PATH, label: text.back() }
      }
      headerActions={
        <ConnectOktaResources
          ref={connectRef}
          autoConnect={!hasEdits}
        />
      }
      contentVariant="unframed"
      footer={
        <>
          <Button
            label={text.cancel()}
            variant="floating"
            isDisabled={isStarting}
            href={isStarting ? undefined : cancelPath}
            onClick={navigate}
          />
          <Button
            label={text.start()}
            variant="primary"
            isDisabled={!canStart || isStarting}
            onClick={() => void startExperiment()}
          />
        </>
      }
    >
      {isStarting && (
        <Box
          role="status"
          sx={styles.starting}
        >
          <span aria-hidden="true">
            <CircularProgress ariaLabel={text.starting()} />
          </span>
          <Paragraph>{text.starting()}</Paragraph>
        </Box>
      )}
      <Box sx={styles.card}>
        <Box sx={styles.form}>
          {!canCreate && (
            <>
              <DismissibleCallout
                role="status"
                severity="warning"
                text={
                  access.isLoading
                    ? text.accessLoading()
                    : access.error
                      ? text.accessError()
                      : text.accessDenied()
                }
              />
              {access.error && (
                <Button
                  label={text.retry()}
                  variant="secondary"
                  onClick={() => void access.refresh()}
                />
              )}
            </>
          )}
          {startError && (
            <Box sx={styles.runNotice}>
              <DismissibleCallout
                role="alert"
                severity="error"
                text={text.submissionError(startError)}
                closeLabel={text.dismissError()}
                onClose={dismissError}
                linkText={
                  startError === "forbidden" ? text.refreshAccess() : undefined
                }
                onLinkClick={
                  startError === "forbidden"
                    ? (event) => {
                        event.preventDefault();
                        if (!access.isLoading) void access.refresh();
                      }
                    : undefined
                }
              />
            </Box>
          )}
          {hasActiveRun && (
            <DismissibleCallout
              severity="info"
              text={text.submissionError("locked")}
            />
          )}
          {rerunEvalId && (configuration.isPending || datasets.isLoading) ? (
            <LoadingSkeleton
              label={detail("loadingConfiguration")}
              rows={4}
              height={56}
            />
          ) : configurationUnavailable ? (
            <>
              <DismissibleCallout
                severity="error"
                role="alert"
                text={detail("configurationUnavailable")}
              />
              <Button
                label={text.retry()}
                variant="secondary"
                onClick={() => {
                  void configuration.refetch();
                  void datasets.refetch();
                }}
              />
            </>
          ) : (
            <>
              <TextField
                label={text.descriptionLabel()}
                placeholder={text.descriptionPlaceholder()}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                hint={text.descriptionUnavailable()}
                isMultiline
                isDisabled={isStarting}
                isFullWidth
                isOptional
              />
              <Select
                id="experiment-evaluation-method"
                label={text.metrics()}
                hint={
                  method === "hitl_2turn"
                    ? `${text.metricsHint()} ${text.hitlHint()}`
                    : text.metricsHint()
                }
                value={
                  availableMethods.some((value) => value === method)
                    ? method
                    : ""
                }
                onChange={(event) =>
                  setMethod(
                    availableMethods.find(
                      (value) => value === event.target.value,
                    ) ?? "",
                  )
                }
                isFullWidth
                isDisabled={isStarting}
                options={[
                  { value: "", text: text.metricsPlaceholder() },
                  ...availableMethods.map((value) => ({
                    value,
                    text: text.method(value),
                  })),
                ]}
              />
              <Box sx={styles.group}>
                <Box>
                  <Paragraph>
                    <strong>{text.datasetAndAgents()}</strong>
                  </Paragraph>
                  <Subordinate>{text.datasetAndAgentsHint()}</Subordinate>
                </Box>
                <Box sx={styles.groupBody}>
                  {rerunEvalId ? (
                    <TextField
                      label={text.dataset()}
                      value={selectedDataset?.name || selectedDataset?.id || ""}
                      isReadOnly
                      isFullWidth
                    />
                  ) : (
                    <DatasetSelection
                      key={datasetId ?? "none"}
                      datasetId={datasetId}
                      onChange={changeDataset}
                      isDisabled={isStarting}
                    />
                  )}
                  {hasDataset && (
                    <>
                      {expected.isError && (
                        <DismissibleCallout
                          severity="warning"
                          role="status"
                          text={text.expectedError()}
                        />
                      )}
                      {missingAgents.length > 0 && (
                        <DismissibleCallout
                          severity="warning"
                          role="status"
                          text={text.missingAgents(missingAgents)}
                        />
                      )}
                      {isLookingUpAgents ? (
                        <LoadingSkeleton
                          label={text.expectedLoading()}
                          rows={2}
                          height={40}
                        />
                      ) : (
                        <Box sx={styles.selection}>
                          {!hasAgents && (
                            <>
                              <Paragraph>
                                <strong>{text.agents()}</strong>
                              </Paragraph>
                              <Paragraph>
                                <span className="text-muted-foreground">
                                  {text.agentsHint()}
                                </span>
                              </Paragraph>
                            </>
                          )}
                          <Box sx={styles.selectionRow}>
                            {agentSelection.agents.length > 0 && (
                              <Box sx={styles.selectionValue}>
                                <Select
                                  label={text.agents()}
                                  hint={
                                    agentSelection.allActive
                                      ? text.picker.allActive()
                                      : rerunEvalId
                                        ? text.agentsHint()
                                        : text.agentsFromDatasetHint()
                                  }
                                  hasMultipleChoices
                                  isReadOnly
                                  isFullWidth
                                  value={agentSelection.agents.map(
                                    (agent) => agent.skill_id,
                                  )}
                                  options={agentSelection.agents.map(
                                    (agent) => ({
                                      value: agent.skill_id,
                                      text: agent.category
                                        ? text.agentOption(
                                            agent.skill_name,
                                            agent.category,
                                          )
                                        : agent.skill_name,
                                    }),
                                  )}
                                />
                              </Box>
                            )}
                            <Button
                              label={
                                hasAgents ? text.updateAgents() : text.select()
                              }
                              ariaLabel={
                                hasAgents
                                  ? text.updateAgents()
                                  : text.selectAgents()
                              }
                              variant="secondary"
                              isDisabled={isStarting}
                              onClick={() => setAgentPickerOpen(true)}
                            />
                          </Box>
                        </Box>
                      )}
                    </>
                  )}
                </Box>
              </Box>
            </>
          )}
        </Box>
      </Box>
      {isAgentPickerOpen && (
        <AgentPicker
          selection={agentSelection}
          onClose={() => setAgentPickerOpen(false)}
          onConfirm={(selection) => {
            setAgentSelection(selection);
            setAgentPickerOpen(false);
          }}
        />
      )}
    </DetailPageTemplate>
  );
}
