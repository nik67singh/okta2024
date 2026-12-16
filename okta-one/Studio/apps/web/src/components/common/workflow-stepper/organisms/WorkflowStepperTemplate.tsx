"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { Box, Heading1, Link, Paragraph } from "@okta/odyssey-react-mui";
import { ArrowLeftIcon } from "@okta/odyssey-react-mui/icons";
import { useStore } from "zustand";
import { WorkflowStepError } from "../atoms/WorkflowStepError";
import { WorkflowStepperFooter } from "../atoms/WorkflowStepperFooter";
import { WorkflowStepContentFrame } from "../molecules/WorkflowStepContentFrame";
import { WorkflowStepperSidebar } from "../molecules/WorkflowStepperSidebar";
import { workflowStepperStyles } from "../WorkflowStepper.styles";
import { createWorkflowStepperStore } from "../store/workflow-stepper-store";
import type {
  WorkflowPendingAction,
  WorkflowStepContext,
  WorkflowStepperTemplateProps,
} from "../types";

export function WorkflowStepperTemplate<TData>({
  activeStepId,
  finalStepAction,
  initialData,
  isCompleteDisabled = false,
  header,
  labels,
  mode = "create",
  navigation = { mode: "completed" },
  notice,
  onComplete,
  onStepChange,
  showStepDescriptions = true,
  steps,
}: WorkflowStepperTemplateProps<TData>) {
  if (steps.length === 0) {
    throw new Error("WorkflowStepperTemplate requires at least one step.");
  }

  const [store] = useState(() => createWorkflowStepperStore(initialData, mode));
  const state = useStore(store);
  const [isFinalActionLoading, setIsFinalActionLoading] = useState(false);
  // Step loading also comes from enter hooks and retries, so the footer spinner
  // only follows Next/Complete while the user's own press is running.
  const [isPrimaryActionPending, setIsPrimaryActionPending] = useState(false);
  const finalActionPending = useRef(false);
  const activeStepIndex =
    activeStepId === undefined
      ? state.activeStepIndex
      : Math.max(
          0,
          steps.findIndex((item) => item.id === activeStepId),
        );
  const step = steps[activeStepIndex];
  const setActiveStepIndex = (index: number) => {
    if (finalActionPending.current) return;
    state.setActiveStepIndex(index);
    if (index !== activeStepIndex) onStepChange?.(steps[index].id);
  };
  const completedStepIds = useMemo(
    () =>
      steps
        .filter((item) => state.stepStates[item.id]?.status === "complete")
        .map((item) => item.id),
    [state.stepStates, steps],
  );
  const canNavigateToStep = (index: number) => {
    if (isFinalActionLoading) return false;
    const target = steps[index];
    if (!target) return false;
    if (index === activeStepIndex) return true;

    const navigationContext = {
      activeStepIndex,
      completedStepIds,
      data: state.data,
      targetStepIndex: index,
    };
    if (navigation.mode === "any") return true;
    if (navigation.mode === "custom")
      return Boolean(navigation.canNavigateToStep?.(target, navigationContext));

    return completedStepIds.includes(target.id);
  };
  const change = (index: number) => {
    if (canNavigateToStep(index)) setActiveStepIndex(index);
  };
  const context: WorkflowStepContext<TData> = {
    data: state.data,
    updateData: state.updateData,
    clearStepError: () => state.setStepError(step.id, undefined),
    goToStep: (stepId) => {
      const index = steps.findIndex((item) => item.id === stepId);
      if (index >= 0) change(index);
    },
    markStepComplete: () => state.completeStep(step.id),
    mode: state.mode,
    setStepError: (error) => state.setStepError(step.id, error),
    setStepLoading: (isLoading) => state.setStepLoading(step.id, isLoading),
  };
  useEffect(() => {
    let isCurrent = true;
    const enter = async () => {
      if (!step.onEnter) return;
      try {
        state.setStepLoading(step.id, true);
        await step.onEnter(context);
      } catch (error) {
        if (isCurrent)
          state.setStepError(step.id, {
            message: error instanceof Error ? error.message : String(error),
            title: labels.stepErrorTitle,
          });
      } finally {
        if (isCurrent) state.setStepLoading(step.id, false);
      }
    };
    void enter();
    return () => {
      isCurrent = false;
    };
    // Enter hooks run only when the active step changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeStepIndex]);
  const next = async () => {
    if (
      finalActionPending.current ||
      (activeStepIndex === steps.length - 1 && isCompleteDisabled)
    )
      return;
    let didComplete = false;
    setIsPrimaryActionPending(true);
    try {
      state.setStepError(step.id, undefined);
      state.setStepLoading(step.id, true);
      await step.validate?.(context);
      if (activeStepIndex === steps.length - 1) {
        // Keep the final step in its loading state while the completion request
        // runs, so Complete stays disabled and a second click cannot submit again.
        await onComplete?.(state.data);
        state.completeStep(step.id);
        didComplete = true;
      } else {
        state.completeStep(step.id);
        didComplete = true;
        setActiveStepIndex(activeStepIndex + 1);
      }
    } catch (error) {
      state.setStepError(step.id, {
        message: error instanceof Error ? error.message : String(error),
        title: labels.stepErrorTitle,
      });
    } finally {
      if (!didComplete) state.setStepLoading(step.id, false);
      setIsPrimaryActionPending(false);
    }
  };
  const stepState = state.stepStates[step.id];
  let pendingAction: WorkflowPendingAction | undefined;
  if (isFinalActionLoading) pendingAction = "final";
  else if (isPrimaryActionPending) pendingAction = "primary";
  const isFinalStepActionDisabled = (data: TData) =>
    typeof finalStepAction?.isDisabled === "function"
      ? finalStepAction.isDisabled(data)
      : finalStepAction?.isDisabled;
  const getFinalStepActionTooltip = (data: TData) =>
    typeof finalStepAction?.tooltip === "function"
      ? finalStepAction.tooltip(data)
      : finalStepAction?.tooltip;
  const getStepActionTooltip = () =>
    typeof step.actionTooltip === "function"
      ? step.actionTooltip(context)
      : step.actionTooltip;
  const runFinalStepAction = async () => {
    if (
      !finalStepAction ||
      isFinalStepActionDisabled(store.getState().data) ||
      (!finalStepAction.showOnAllSteps &&
        activeStepIndex !== steps.length - 1) ||
      finalActionPending.current ||
      Object.values(store.getState().stepStates).some(
        (stepState) => stepState.status === "loading",
      )
    )
      return;

    finalActionPending.current = true;
    setIsFinalActionLoading(true);
    store.getState().setStepError(step.id, undefined);
    try {
      await finalStepAction.onClick(store.getState().data, context);
    } catch (error) {
      store.getState().setStepError(step.id, {
        message: error instanceof Error ? error.message : String(error),
        title: labels.stepErrorTitle,
      });
    } finally {
      finalActionPending.current = false;
      setIsFinalActionLoading(false);
    }
  };
  const retry = async () => {
    if (!step.onRetry) return;
    try {
      state.setStepLoading(step.id, true);
      await step.onRetry(context);
      state.setStepError(step.id, undefined);
    } catch (error) {
      state.setStepError(step.id, {
        message: error instanceof Error ? error.message : String(error),
        title: labels.stepErrorTitle,
      });
    } finally {
      state.setStepLoading(step.id, false);
    }
  };
  return (
    <Box sx={workflowStepperStyles.page}>
      {/* Header and notices share the page's first grid row, so the steps keep
          the remaining height whether or not a notice is showing. */}
      <Box>
        {header ? (
          <Box
            component="header"
            sx={workflowStepperStyles.header}
          >
            {header.backLink ? (
              <Box sx={workflowStepperStyles.headerBackLink}>
                <Link
                  href={header.backLink.href}
                  onClick={header.backLink.onClick}
                  icon={<ArrowLeftIcon />}
                >
                  {header.backLink.label}
                </Link>
              </Box>
            ) : null}
            <Heading1>{header.title}</Heading1>
            {header.subtitle ? (
              <Box sx={workflowStepperStyles.headerDescription}>
                <Paragraph>
                  {typeof header.subtitle === "function"
                    ? header.subtitle()
                    : header.subtitle}
                </Paragraph>
              </Box>
            ) : null}
            {header.description ? (
              <Box sx={workflowStepperStyles.headerDescription}>
                <Paragraph>{header.description}</Paragraph>
              </Box>
            ) : null}
          </Box>
        ) : null}
        {notice ? <Box sx={workflowStepperStyles.notice}>{notice}</Box> : null}
      </Box>
      <Box sx={workflowStepperStyles.root}>
        <Box
          component="nav"
          aria-label="Workflow steps"
          sx={workflowStepperStyles.sidebar}
        >
          <WorkflowStepperSidebar
            activeStepIndex={activeStepIndex}
            canNavigateToStep={canNavigateToStep}
            data={state.data}
            onChange={change}
            showStepDescriptions={showStepDescriptions}
            steps={steps}
            stepStates={state.stepStates}
          />
        </Box>
        <Box
          component="section"
          aria-label={step.label}
          sx={workflowStepperStyles.content}
        >
          <Box sx={workflowStepperStyles.body}>
            <WorkflowStepContentFrame
              description={step.description}
              showHeader={step.showContentHeader}
              title={step.label}
            >
              {stepState?.error ? (
                <WorkflowStepError
                  error={stepState.error}
                  onDismiss={context.clearStepError}
                  onRetry={step.onRetry ? () => void retry() : undefined}
                  retryLabel={labels.retry}
                />
              ) : null}
              {step.render(context)}
            </WorkflowStepContentFrame>
          </Box>
        </Box>
        <Box sx={workflowStepperStyles.footer}>
          <WorkflowStepperFooter
            currentStep={activeStepIndex}
            finalStepAction={
              finalStepAction
                ? {
                    tooltip: getFinalStepActionTooltip(state.data),
                    label: finalStepAction.label,
                    isDisabled:
                      isFinalStepActionDisabled(state.data) ||
                      Object.values(state.stepStates).some(
                        (stepState) => stepState.status === "loading",
                      ),
                    onClick: runFinalStepAction,
                    showOnAllSteps: finalStepAction.showOnAllSteps,
                  }
                : undefined
            }
            isLoading={isFinalActionLoading || stepState?.status === "loading"}
            pendingAction={pendingAction}
            isNextDisabled={
              step.isNextDisabled?.(context) ||
              (activeStepIndex === steps.length - 1 && isCompleteDisabled)
            }
            primaryActionTooltip={getStepActionTooltip()}
            labels={labels}
            onNext={() => void next()}
            onPrevious={() =>
              setActiveStepIndex(Math.max(0, activeStepIndex - 1))
            }
            totalSteps={steps.length}
          />
        </Box>
      </Box>
    </Box>
  );
}
