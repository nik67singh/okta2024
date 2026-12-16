import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  PalettePrimaryMain,
  TypographyColorHeading,
  TypographyColorSubordinate,
} from "@okta/odyssey-design-tokens";
import { OinStepper, OinStepperNavigation } from "./OinStepper";

const steps = [
  {
    id: "profile",
    label: "Add expert agent profile",
    status: "success" as const,
  },
  {
    id: "utterances",
    label: "Set utterances",
    status: "neutral" as const,
  },
  {
    id: "tools",
    label: "Choose MCP tools",
    status: "neutral" as const,
  },
];

function hexToRgb(hex: string) {
  const normalized = hex.replace("#", "");
  const value = Number.parseInt(normalized, 16);

  return `rgb(${(value >> 16) & 255}, ${(value >> 8) & 255}, ${value & 255})`;
}

describe("OinStepper", () => {
  it("keeps an invalid step's normal colours, unchecked and clickable", () => {
    const change = jest.fn();
    render(
      <OinStepper
        activeStep={1}
        completedSteps={new Set([0])}
        onChange={change}
        steps={[{ ...steps[0], status: "danger" }, steps[1]]}
      />,
    );
    const step = screen.getByRole("button", {
      name: "Add expert agent profile",
    });
    expect(step).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Add expert agent profile")).toHaveStyle({
      color: hexToRgb(TypographyColorSubordinate),
    });
    expect(step.querySelector(".Mui-completed")).toBeNull();
    fireEvent.click(step);
    expect(change).toHaveBeenCalledWith(0);
  });

  it("keeps the active step blue when it has errors", () => {
    render(
      <OinStepper
        activeStep={0}
        completedSteps={new Set()}
        onChange={jest.fn()}
        steps={[{ ...steps[0], status: "danger" }, steps[1]]}
      />,
    );
    expect(screen.getByText("Add expert agent profile")).toHaveStyle({
      color: hexToRgb(PalettePrimaryMain),
    });
  });

  it.each([0, 1, 2])(
    "shows an opted-in save action on step %s",
    (currentStep) => {
      const save = jest.fn();
      render(
        <OinStepperNavigation
          currentStep={currentStep}
          totalSteps={3}
          isLoading={false}
          finalStepAction={{
            label: "Save as draft",
            onClick: save,
            showOnAllSteps: true,
          }}
          labels={{
            previous: "Previous",
            next: "Next",
            complete: "Submit",
            working: "Saving…",
            retry: "Retry",
            stepErrorTitle: "Step error",
          }}
          onNext={jest.fn()}
          onPrevious={jest.fn()}
        />,
      );
      expect(
        screen.getAllByRole("button").map((button) => button.textContent),
      ).toEqual([
        "Previous",
        "Save as draft",
        currentStep === 2 ? "Submit" : "Next",
      ]);
      fireEvent.click(screen.getByRole("button", { name: "Save as draft" }));
      expect(save).toHaveBeenCalledTimes(1);
    },
  );

  it("shows the final secondary action between Previous and disabled Submit", () => {
    const save = jest.fn();
    const next = jest.fn();
    const props = {
      finalStepAction: { label: "Save for later", onClick: save },
      isLoading: false,
      labels: {
        complete: "Submit expert agent",
        next: "Next",
        previous: "Previous",
        working: "Saving…",
        retry: "Retry",
        stepErrorTitle: "Step error",
      },
      onNext: next,
      onPrevious: jest.fn(),
      totalSteps: 3,
    };
    const { rerender } = render(
      <OinStepperNavigation
        {...props}
        currentStep={1}
      />,
    );
    expect(
      screen.queryByRole("button", { name: "Save for later" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeInTheDocument();
    rerender(
      <OinStepperNavigation
        {...props}
        currentStep={2}
        isNextDisabled
      />,
    );
    expect(
      screen.getAllByRole("button").map((button) => button.textContent),
    ).toEqual(["Previous", "Save for later", "Submit expert agent"]);
    expect(screen.getByRole("button", { name: "Save for later" })).toHaveClass(
      "MuiButton-secondary",
    );
    const submit = screen.getByRole("button", { name: "Submit expert agent" });
    expect(submit).toHaveClass("MuiButton-primary");
    expect(submit).toHaveAttribute("aria-disabled", "true");
    fireEvent.click(submit);
    expect(next).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Save for later" }));
    expect(save).toHaveBeenCalledTimes(1);
    rerender(
      <OinStepperNavigation
        {...props}
        currentStep={2}
        isNextDisabled
        isLoading
      />,
    );
    for (const button of screen.getAllByRole("button")) {
      expect(button).toHaveAttribute("aria-disabled", "true");
      fireEvent.click(button);
    }
    expect(save).toHaveBeenCalledTimes(1);
    expect(props.onPrevious).not.toHaveBeenCalled();
  });

  it("shows action tooltips only while their actions are disabled", async () => {
    const user = userEvent.setup();
    const props = {
      currentStep: 1,
      finalStepAction: {
        isDisabled: true,
        label: "Save as draft",
        onClick: jest.fn(),
        showOnAllSteps: true,
        tooltip: "Add more utterances before saving",
      },
      isLoading: false,
      isNextDisabled: true,
      labels: {
        complete: "Submit",
        next: "Next",
        previous: "Previous",
        working: "Saving…",
        retry: "Retry",
        stepErrorTitle: "Step error",
      },
      onNext: jest.fn(),
      onPrevious: jest.fn(),
      primaryActionTooltip: "Add more utterances to continue",
      totalSteps: 3,
    };
    const { rerender } = render(<OinStepperNavigation {...props} />);

    await user.hover(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Add more utterances to continue",
    );
    await user.unhover(screen.getByRole("button", { name: "Next" }));
    await waitFor(() =>
      expect(screen.queryByRole("tooltip")).not.toBeInTheDocument(),
    );

    await user.hover(screen.getByRole("button", { name: "Save as draft" }));
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "Add more utterances before saving",
    );
    await user.unhover(screen.getByRole("button", { name: "Save as draft" }));
    await waitFor(() =>
      expect(screen.queryByRole("tooltip")).not.toBeInTheDocument(),
    );

    rerender(
      <OinStepperNavigation
        {...props}
        finalStepAction={{ ...props.finalStepAction, isDisabled: false }}
        isNextDisabled={false}
      />,
    );
    await user.hover(screen.getByRole("button", { name: "Next" }));
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    rerender(
      <OinStepperNavigation
        {...props}
        isLoading
      />,
    );
    await user.hover(screen.getByRole("button", { name: "Save as draft" }));
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("styles completed, current, and upcoming step labels like the Odyssey stepper", () => {
    render(
      <OinStepper
        activeStep={1}
        completedSteps={new Set([0])}
        onChange={jest.fn()}
        steps={steps}
      />,
    );

    const completedStep = screen.getByText("Add expert agent profile");
    const currentStep = screen.getByText("Set utterances");
    const upcomingStep = screen.getByText("Choose MCP tools");

    expect(completedStep).toHaveStyle({
      color: hexToRgb(TypographyColorHeading),
      fontSize: "1.143rem",
      fontWeight: "700",
      lineHeight: "1.3",
    });
    expect(currentStep).toHaveStyle({
      color: hexToRgb(PalettePrimaryMain),
      fontSize: "1.143rem",
      fontWeight: "700",
      lineHeight: "1.3",
    });
    expect(upcomingStep).toHaveStyle({
      color: hexToRgb(TypographyColorSubordinate),
      fontSize: "1.143rem",
      fontWeight: "700",
      lineHeight: "1.3",
    });
  });

  it("does not render the old active step row background", () => {
    render(
      <OinStepper
        activeStep={1}
        completedSteps={new Set([0])}
        onChange={jest.fn()}
        steps={steps}
      />,
    );

    const currentStepButton = screen.getByRole("button", {
      current: "step",
      name: "Set utterances",
    });

    expect(currentStepButton).not.toHaveStyle({
      backgroundColor: "rgb(239, 241, 253)",
    });
  });

  it("adds stable test ids for Playwright step navigation", () => {
    render(
      <OinStepper
        activeStep={1}
        completedSteps={new Set([0])}
        onChange={jest.fn()}
        steps={steps}
      />,
    );

    expect(screen.getByTestId("workflow-step-profile")).toBeInTheDocument();
    expect(screen.getByTestId("workflow-step-utterances")).toBeInTheDocument();
    expect(screen.getByTestId("workflow-step-tools")).toBeInTheDocument();
  });

  it("adds stable test ids for Playwright footer actions", () => {
    render(
      <OinStepperNavigation
        currentStep={1}
        isLoading={false}
        labels={{
          complete: "Save changes",
          next: "Next",
          previous: "Previous",
          working: "Saving…",
          retry: "Retry",
          stepErrorTitle: "Step error",
        }}
        onNext={jest.fn()}
        onPrevious={jest.fn()}
        totalSteps={3}
      />,
    );

    expect(screen.getByTestId("workflow-stepper-previous")).toBeInTheDocument();
    expect(screen.getByTestId("workflow-stepper-next")).toBeInTheDocument();
  });

  it("uses the complete action test id on the final step", () => {
    render(
      <OinStepperNavigation
        currentStep={2}
        isLoading={false}
        labels={{
          complete: "Save changes",
          next: "Next",
          previous: "Previous",
          working: "Saving…",
          retry: "Retry",
          stepErrorTitle: "Step error",
        }}
        onNext={jest.fn()}
        onPrevious={jest.fn()}
        totalSteps={3}
      />,
    );

    expect(screen.getByTestId("workflow-stepper-complete")).toBeInTheDocument();
  });
});

describe("OinStepperNavigation pending action", () => {
  const baseProps = {
    currentStep: 2,
    finalStepAction: { label: "Save as draft", onClick: jest.fn() },
    labels: {
      complete: "Submit for review",
      next: "Next",
      previous: "Previous",
      working: "Saving…",
      retry: "Retry",
      stepErrorTitle: "Step error",
    },
    onNext: jest.fn(),
    onPrevious: jest.fn(),
    totalSteps: 3,
  };

  it.each([
    ["final", "Save as draft", "Submit for review"],
    ["primary", "Submit for review", "Save as draft"],
  ] as const)(
    "shows a spinner only on the %s button and announces the wait",
    (pendingAction, busyLabel, idleLabel) => {
      render(
        <OinStepperNavigation
          {...baseProps}
          isLoading
          pendingAction={pendingAction}
        />,
      );

      const busy = screen.getByRole("button", { name: busyLabel });
      const idle = screen.getByRole("button", { name: idleLabel });
      expect(busy.querySelector(".MuiCircularProgress-root")).not.toBeNull();
      expect(idle.querySelector(".MuiCircularProgress-root")).toBeNull();
      // Every footer button stays disabled while the action runs.
      for (const button of screen.getAllByRole("button")) {
        expect(button).toHaveAttribute("aria-disabled", "true");
      }
      expect(screen.getByRole("status")).toHaveTextContent("Saving…");
    },
  );

  it("shows no spinner for loading that no footer button started", () => {
    render(
      <OinStepperNavigation
        {...baseProps}
        isLoading
      />,
    );

    expect(document.querySelector(".MuiCircularProgress-root")).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent("");
  });
});
