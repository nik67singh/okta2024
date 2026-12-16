import CheckIcon from "@mui/icons-material/Check";
import {
  Box,
  Step,
  StepButton,
  StepLabel,
  Stepper as MuiStepper,
  type StepIconProps,
} from "@mui/material";
import { styled } from "@mui/material/styles";
import {
  BorderColorDisplay,
  BorderRadiusMain,
  HueNeutralWhite,
  PalettePrimaryMain,
  PaletteSuccessMain,
  PaletteWarningDarker,
  PaletteWarningLighter,
  PaletteWarningMain,
  Spacing1,
  Spacing2,
  Spacing3,
  Spacing6,
  TypographyColorHeading,
  TypographyColorSubordinate,
  TypographyLineHeightBody,
  TypographySizeSubordinate,
} from "@okta/odyssey-design-tokens";
import {
  Button,
  CircularProgress,
  ScreenReaderText,
  Tooltip,
} from "@okta/odyssey-react-mui";
import {
  ChevronLeftIcon,
  ChevronRightIcon,
} from "@okta/odyssey-react-mui/icons";
import type { ReactElement, ReactNode } from "react";
import { workflowStepperTranslations } from "../translations";
import type {
  WorkflowPendingAction,
  WorkflowStepNavigationStatus,
  WorkflowStepperLabels,
} from "../types";

type OinStep = {
  description?: ReactNode;
  hasError?: boolean;
  id: string;
  isDisabled?: boolean;
  label: ReactNode;
  status: WorkflowStepNavigationStatus;
};

const navigationStatusStyles: Record<
  WorkflowStepNavigationStatus,
  {
    activeBackgroundColor?: string;
    circleBackgroundColor?: string;
    circleColor?: string;
  }
> = {
  // The OIN stepper design has no error state, so a step with errors keeps the
  // neutral/active look; the step's own error callout explains the problem.
  // TODO: restore a danger style if the Odyssey OIN stepper adds one.
  danger: {},
  neutral: {},
  success: {
    circleBackgroundColor: PaletteSuccessMain,
    circleColor: HueNeutralWhite,
  },
  warning: {
    activeBackgroundColor: PaletteWarningLighter,
    circleBackgroundColor: PaletteWarningMain,
    circleColor: PaletteWarningDarker,
  },
};

const StepTitle = styled("span", {
  shouldForwardProp: (prop) => prop !== "$color",
})<{ $color: string }>(({ $color }) => ({
  color: $color,
  fontSize: "1.143rem",
  fontWeight: 700,
  lineHeight: 1.3,
}));

const StepDescription = styled("span", {
  shouldForwardProp: (prop) => prop !== "$color",
})<{ $color?: string }>(({ $color, theme }) => ({
  color: $color ?? theme.palette.text.secondary,
  display: "block",
  fontSize: TypographySizeSubordinate,
  lineHeight: TypographyLineHeightBody,
  marginTop: Spacing1,
}));

const NavigationContainer = styled(Box)(() => ({
  display: "flex",
  flexWrap: "wrap",
  gap: Spacing1,
  marginTop: Spacing1,
}));

const NavigationAction = styled("span")({
  display: "inline-flex",
  "& button[aria-disabled='true']": {
    pointerEvents: "auto !important",
  },
});

function DisabledActionTooltip({
  children,
  text,
}: {
  children: ReactElement;
  text?: string;
}) {
  return text ? (
    <Tooltip
      ariaType="description"
      placement="top"
      text={text}
    >
      {children}
    </Tooltip>
  ) : (
    children
  );
}

const StyledStep = styled(Step)(() => ({
  position: "relative",
  "&:not(:last-of-type)::after": {
    backgroundColor: BorderColorDisplay,
    blockSize:
      "calc(100% - " + Spacing6 + " - " + Spacing2 + " + " + Spacing3 + ")",
    content: "''",
    inlineSize: 2,
    insetBlockStart:
      "calc(" + Spacing2 + " + " + Spacing6 + " + " + Spacing1 + ")",
    insetInlineStart: "calc((" + Spacing6 + " / 2) - 1px)",
    pointerEvents: "none",
    position: "absolute",
    zIndex: 3,
  },
}));

const StyledStepButton = styled(StepButton)(() => ({
  alignItems: "center",
  borderRadius: BorderRadiusMain,
  justifyContent: "flex-start",
  minHeight: "3.5rem",
  paddingBlock: Spacing2,
  paddingInline: Spacing2,
  textAlign: "start",
  width: "100%",
  position: "relative",
  zIndex: 2,
  "& .MuiStepLabel-root": {
    alignItems: "center",
    padding: 0,
    width: "100%",
  },
  "& .MuiStepLabel-iconContainer": {
    paddingInlineEnd: Spacing2,
  },
  "& .MuiStepLabel-label": {
    fontSize: "1.143rem",
    fontWeight: 700,
    lineHeight: 1.3,
  },
}));

const StepIcon = ({
  active,
  className,
  completed,
  icon,
  status,
}: StepIconProps & { status: WorkflowStepNavigationStatus }) => {
  const statusStyles = navigationStatusStyles[status];

  return (
    <Box
      aria-hidden="true"
      className={className}
      sx={(theme) => ({
        alignItems: "center",
        backgroundColor:
          statusStyles.circleBackgroundColor ??
          (active ? PalettePrimaryMain : HueNeutralWhite),
        border:
          statusStyles.circleBackgroundColor || active
            ? "none"
            : `1px solid ${BorderColorDisplay}`,
        borderRadius: "50%",
        color:
          statusStyles.circleColor ??
          (active ? HueNeutralWhite : theme.palette.text.secondary),
        display: "flex",
        fontSize: "1rem",
        height: Spacing6,
        justifyContent: "center",
        width: Spacing6,
        flexShrink: 0,
      })}
    >
      {completed ? <CheckIcon fontSize="inherit" /> : icon}
    </Box>
  );
};

export function OinStepper({
  activeStep,
  completedSteps,
  onChange,
  steps,
}: {
  activeStep: number;
  completedSteps: Set<number>;
  onChange: (step: number) => void;
  steps: readonly OinStep[];
}) {
  return (
    <MuiStepper
      activeStep={activeStep}
      connector={null}
      nonLinear
      orientation="vertical"
      sx={{ gap: Spacing3 }}
    >
      {steps.map((step, index) => {
        const isActive = activeStep === index;
        const hasError = step.hasError || step.status === "danger";
        // A step with errors is not shown as done, but keeps the normal colours.
        const isCompleted = completedSteps.has(index) && !hasError;
        const stepLabelColor = isActive
          ? PalettePrimaryMain
          : isCompleted
            ? TypographyColorHeading
            : TypographyColorSubordinate;

        return (
          <StyledStep
            completed={isCompleted}
            key={step.id}
          >
            <StyledStepButton
              aria-current={isActive ? "step" : undefined}
              aria-invalid={hasError || undefined}
              data-testid={`workflow-step-${step.id}`}
              data-workflow-step-status={step.status}
              disabled={step.isDisabled}
              onClick={() => onChange(index)}
            >
              <StepLabel
                StepIconComponent={(props) => (
                  <StepIcon
                    {...props}
                    status={step.status}
                  />
                )}
              >
                <StepTitle $color={stepLabelColor}>{step.label}</StepTitle>
                {step.description ? (
                  <StepDescription $color={stepLabelColor}>
                    {step.description}
                  </StepDescription>
                ) : null}
              </StepLabel>
            </StyledStepButton>
          </StyledStep>
        );
      })}
    </MuiStepper>
  );
}

export function OinStepperNavigation({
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
  const isLastStep = currentStep === totalSteps - 1;
  const activeAction = isLoading ? pendingAction : undefined;
  // Odyssey's Button has no loading state, so the spinner takes the button's
  // start icon. The polite status region announces the wait once.
  const finalSpinner =
    activeAction === "final" ? <CircularProgress /> : undefined;
  const primarySpinner =
    activeAction === "primary" ? <CircularProgress /> : undefined;

  return (
    <NavigationContainer>
      <span
        aria-live="polite"
        role="status"
      >
        <ScreenReaderText>
          {activeAction
            ? (labels.working ?? workflowStepperTranslations.actions.working())
            : ""}
        </ScreenReaderText>
      </span>
      <NavigationAction data-testid="workflow-stepper-previous">
        <Button
          isDisabled={isLoading || currentStep === 0}
          label={labels.previous}
          onClick={onPrevious}
          startIcon={<ChevronLeftIcon />}
          variant="secondary"
        />
      </NavigationAction>
      {finalStepAction &&
      (finalStepAction.showOnAllSteps || currentStep === totalSteps - 1) ? (
        <NavigationAction>
          <DisabledActionTooltip
            text={
              !isLoading && finalStepAction.isDisabled
                ? finalStepAction.tooltip
                : undefined
            }
          >
            <Button
              isDisabled={isLoading || finalStepAction.isDisabled}
              label={finalStepAction.label}
              onClick={finalStepAction.onClick}
              startIcon={finalSpinner}
              variant="secondary"
            />
          </DisabledActionTooltip>
        </NavigationAction>
      ) : null}
      <NavigationAction
        data-testid={
          currentStep === totalSteps - 1
            ? "workflow-stepper-complete"
            : "workflow-stepper-next"
        }
      >
        <DisabledActionTooltip
          text={!isLoading && isNextDisabled ? primaryActionTooltip : undefined}
        >
          <Button
            isDisabled={isLoading || isNextDisabled}
            label={isLastStep ? labels.complete : labels.next}
            onClick={onNext}
            startIcon={primarySpinner}
            // The chevron hides on the last step and while Next is spinning.
            endIcon={
              isLastStep || primarySpinner ? undefined : <ChevronRightIcon />
            }
            variant="primary"
          />
        </DisabledActionTooltip>
      </NavigationAction>
    </NavigationContainer>
  );
}
