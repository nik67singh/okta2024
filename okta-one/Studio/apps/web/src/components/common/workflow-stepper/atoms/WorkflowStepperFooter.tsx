import { OinStepperNavigation } from "../adapters/OinStepper";
import type { WorkflowPendingAction, WorkflowStepperLabels } from "../types";

export function WorkflowStepperFooter({
  currentStep,
  finalStepAction,
  isNextDisabled,
  isLoading,
  labels,
  pendingAction,
  primaryActionTooltip,
  onNext,
  onPrevious,
  totalSteps,
}: {
  currentStep: number;
  finalStepAction?: {
    tooltip?: string;
    isDisabled?: boolean;
    label: string;
    onClick: () => void;
    showOnAllSteps?: boolean;
  };
  isNextDisabled?: boolean;
  primaryActionTooltip?: string;
  isLoading: boolean;
  labels: WorkflowStepperLabels;
  pendingAction?: WorkflowPendingAction;
  onNext: () => void;
  onPrevious: () => void;
  totalSteps: number;
}) {
  return (
    <OinStepperNavigation
      currentStep={currentStep}
      finalStepAction={finalStepAction}
      isNextDisabled={isNextDisabled}
      isLoading={isLoading}
      labels={labels}
      pendingAction={pendingAction}
      primaryActionTooltip={primaryActionTooltip}
      onPrevious={onPrevious}
      onNext={onNext}
      totalSteps={totalSteps}
    />
  );
}
