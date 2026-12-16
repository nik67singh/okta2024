import type { MouseEventHandler, ReactNode } from "react";

export type WorkflowStepStatus = "idle" | "loading" | "complete" | "error";
export type WorkflowMode = "create" | "edit";

export type WorkflowStepNavigationStatus =
  "neutral" | "danger" | "warning" | "success";

export type WorkflowStepError = { message: string; title?: string };

export type WorkflowStepState = {
  error?: WorkflowStepError;
  status: WorkflowStepStatus;
};

export type WorkflowStepContext<TData> = {
  clearStepError: () => void;
  data: TData;
  goToStep: (stepId: string) => void;
  markStepComplete: () => void;
  mode: WorkflowMode;
  setStepError: (error: WorkflowStepError) => void;
  setStepLoading: (isLoading: boolean) => void;
  updateData: (update: Partial<TData> | ((data: TData) => TData)) => void;
};

export type WorkflowNavigationContext<TData> = {
  activeStepIndex: number;
  completedStepIds: readonly string[];
  data: TData;
  targetStepIndex: number;
};

export type WorkflowNavigationConfig<TData> = {
  canNavigateToStep?: (
    target: WorkflowStepDefinition<TData>,
    context: WorkflowNavigationContext<TData>,
  ) => boolean;
  mode?: "completed" | "any" | "custom";
};

export type WorkflowStepDefinition<TData> = {
  description?: string;
  id: string;
  isNextDisabled?: (context: WorkflowStepContext<TData>) => boolean;
  actionTooltip?:
    string | ((context: WorkflowStepContext<TData>) => string | undefined);
  isOptional?: boolean;
  label: string;
  navigationStatus?:
    | WorkflowStepNavigationStatus
    | ((data: TData) => WorkflowStepNavigationStatus);
  onEnter?: (context: WorkflowStepContext<TData>) => Promise<void> | void;
  onRetry?: (context: WorkflowStepContext<TData>) => Promise<void> | void;
  render: (context: WorkflowStepContext<TData>) => ReactNode;
  showContentHeader?: boolean;
  validate?: (context: WorkflowStepContext<TData>) => Promise<void> | void;
};

// Which footer button started the work in progress, so only that button shows a
// spinner while every footer button stays disabled.
export type WorkflowPendingAction = "final" | "primary";

export type WorkflowStepperLabels = {
  complete: string;
  next: string;
  previous: string;
  retry: string;
  stepErrorTitle: string;
  // Announced while a footer action runs. Defaults to the shared "Saving…".
  working?: string;
};

export type WorkflowStepperHeader = {
  subtitle?: ReactNode | (() => ReactNode);
  backLink?: {
    href: string;
    label: string;
    onClick?: MouseEventHandler<HTMLAnchorElement>;
  };
  description?: ReactNode;
  title: string;
};

export type WorkflowStepperTemplateProps<TData> = {
  activeStepId?: string;
  finalStepAction?: {
    tooltip?: string | ((data: TData) => string | undefined);
    isDisabled?: boolean | ((data: TData) => boolean);
    label: string;
    onClick: (
      data: TData,
      context: WorkflowStepContext<TData>,
    ) => Promise<void> | void;
    showOnAllSteps?: boolean;
  };
  header?: WorkflowStepperHeader;
  initialData: TData;
  isCompleteDisabled?: boolean;
  labels: WorkflowStepperLabels;
  mode?: WorkflowMode;
  navigation?: WorkflowNavigationConfig<TData>;
  // Page-level banners and callouts, rendered inset between the header and the
  // steps so they stay inside the fixed-height shell.
  notice?: ReactNode;
  onComplete?: (data: TData) => Promise<void> | void;
  onStepChange?: (stepId: string) => void;
  showStepDescriptions?: boolean;
  steps: readonly WorkflowStepDefinition<TData>[];
};
