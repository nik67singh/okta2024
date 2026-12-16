import { OinStepper } from "../adapters/OinStepper";
import type {
  WorkflowStepDefinition,
  WorkflowStepNavigationStatus,
  WorkflowStepState,
} from "../types";

export function WorkflowStepperSidebar<TData>({
  activeStepIndex,
  canNavigateToStep,
  data,
  onChange,
  showStepDescriptions,
  steps,
  stepStates,
}: {
  activeStepIndex: number;
  canNavigateToStep: (index: number) => boolean;
  data: TData;
  onChange: (index: number) => void;
  showStepDescriptions: boolean;
  steps: readonly WorkflowStepDefinition<TData>[];
  stepStates: Record<string, WorkflowStepState>;
}) {
  return (
    <OinStepper
      activeStep={activeStepIndex}
      completedSteps={
        new Set(
          steps.flatMap((step, index) =>
            stepStates[step.id]?.status === "complete" &&
            getNavigationStatus(step, stepStates[step.id], data) !== "danger"
              ? [index]
              : [],
          ),
        )
      }
      onChange={onChange}
      steps={steps.map((step, index) => ({
        description: showStepDescriptions ? step.description : undefined,
        hasError:
          getNavigationStatus(step, stepStates[step.id], data) === "danger",
        id: step.id,
        isDisabled: !canNavigateToStep(index),
        label: step.label,
        status: getNavigationStatus(step, stepStates[step.id], data),
      }))}
    />
  );
}

function getNavigationStatus<TData>(
  step: WorkflowStepDefinition<TData>,
  state: WorkflowStepState | undefined,
  data: TData,
): WorkflowStepNavigationStatus {
  const declaredStatus =
    typeof step.navigationStatus === "function"
      ? step.navigationStatus(data)
      : step.navigationStatus;
  if (state?.status === "error" || declaredStatus === "danger") return "danger";
  if (state?.status === "complete") return "success";
  return declaredStatus ?? "neutral";
}
