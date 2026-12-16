import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { WorkflowStepperTemplate } from "./WorkflowStepperTemplate";
import type { WorkflowStepDefinition } from "../types";

jest.mock("../adapters/OinStepper", () => ({
  OinStepper: ({
    activeStep,
    completedSteps,
    onChange,
    steps,
  }: {
    activeStep: number;
    completedSteps: Set<number>;
    onChange: (index: number) => void;
    steps: {
      description?: string;
      isDisabled?: boolean;
      label: string;
      status: "neutral" | "danger" | "warning" | "success";
    }[];
  }) => (
    <div>
      {steps.map((step, index) => (
        <div key={step.label}>
          <button
            aria-current={index === activeStep ? "step" : undefined}
            data-complete={completedSteps.has(index)}
            data-status={step.status}
            disabled={step.isDisabled}
            onClick={() => onChange(index)}
            type="button"
          >
            {step.label}
          </button>
          {step.description ? (
            <span data-testid={`step-description-${index}`}>
              {step.description}
            </span>
          ) : null}
        </div>
      ))}
    </div>
  ),
  OinStepperNavigation: ({
    currentStep,
    totalSteps,
    finalStepAction,
    isLoading,
    isNextDisabled,
    onPrevious,
    onNext,
    pendingAction,
  }: {
    currentStep: number;
    totalSteps: number;
    finalStepAction?: {
      isDisabled?: boolean;
      label: string;
      onClick: () => void;
      showOnAllSteps?: boolean;
    };
    isLoading: boolean;
    isNextDisabled?: boolean;
    onPrevious: () => void;
    onNext: () => void;
    pendingAction?: string;
  }) => (
    <div data-pending-action={pendingAction ?? ""}>
      <button
        disabled={isLoading}
        onClick={onPrevious}
        type="button"
      >
        Previous
      </button>
      {finalStepAction &&
      (finalStepAction.showOnAllSteps || currentStep === totalSteps - 1) ? (
        <button
          disabled={isLoading || finalStepAction.isDisabled}
          onClick={finalStepAction.onClick}
        >
          {finalStepAction.label}
        </button>
      ) : null}
      <button
        disabled={isLoading || isNextDisabled}
        onClick={onNext}
        type="button"
      >
        Next
      </button>
    </div>
  ),
}));

const labels = {
  complete: "Complete",
  next: "Next",
  previous: "Previous",
  retry: "Retry",
  stepErrorTitle: "Step error",
};

const steps: readonly WorkflowStepDefinition<{ value: string }>[] = [
  { id: "one", label: "One", render: () => <p>One content</p> },
  { id: "two", label: "Two", render: () => <p>Two content</p> },
  { id: "three", label: "Three", render: () => <p>Three content</p> },
];

describe("WorkflowStepperTemplate", () => {
  it("waits for step entry and exposes step navigation and state callbacks", async () => {
    let finish!: () => void;
    const entered = new Promise<void>((resolve) => {
      finish = resolve;
    });
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        navigation={{ mode: "any" }}
        steps={[
          {
            ...steps[0],
            onEnter: async () => {
              await entered;
            },
            render: (context) => (
              <>
                <button onClick={() => context.goToStep("missing")}>
                  Unknown step
                </button>
                <button onClick={() => context.goToStep("two")}>
                  Go to two
                </button>
                <button onClick={() => context.markStepComplete()}>
                  Mark complete
                </button>
                <button
                  onClick={() =>
                    context.setStepError({
                      title: "Problem",
                      message: "Fix me",
                    })
                  }
                >
                  Set error
                </button>
                <button onClick={() => context.clearStepError()}>
                  Clear error
                </button>
                <button onClick={() => context.setStepLoading(true)}>
                  Set loading
                </button>
              </>
            ),
          },
          steps[1],
        ]}
      />,
    );
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    await act(async () => {
      finish();
      await entered;
    });
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Unknown step" }));
    expect(screen.queryByText("Two content")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Mark complete" }));
    expect(screen.getByRole("button", { name: "One" })).toHaveAttribute(
      "data-complete",
      "true",
    );
    fireEvent.click(screen.getByRole("button", { name: "Set error" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Fix me");
    fireEvent.click(screen.getByRole("button", { name: "Clear error" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Set loading" }));
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Go to two" }));
    expect(screen.getByText("Two content")).toBeVisible();
  });

  it.each([new Error("Entry failed"), "Entry failed"])(
    "handles entry failure and failed retry: %s",
    async (failure) => {
      const onRetry = jest
        .fn()
        .mockRejectedValueOnce(failure)
        .mockResolvedValue(undefined);
      render(
        <WorkflowStepperTemplate
          initialData={{ value: "" }}
          labels={labels}
          steps={[
            {
              ...steps[0],
              onEnter: async () => {
                throw failure;
              },
              onRetry,
            },
            steps[1],
          ]}
        />,
      );
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Entry failed",
      );
      fireEvent.click(screen.getByRole("link", { name: "Retry" }));
      await waitFor(() => expect(onRetry).toHaveBeenCalledTimes(1));
      expect(screen.getByRole("alert")).toHaveTextContent("Entry failed");
      await waitFor(() =>
        expect(screen.getByRole("button", { name: "Next" })).toBeEnabled(),
      );
      fireEvent.click(screen.getByRole("link", { name: "Retry" }));
      await waitFor(() =>
        expect(screen.queryByRole("alert")).not.toBeInTheDocument(),
      );
      expect(onRetry).toHaveBeenCalledTimes(2);
    },
  );

  it("ignores late entry failures after moving to another step", async () => {
    let reject!: (error: Error) => void;
    const pending = new Promise<void>((_, rejectPromise) => {
      reject = rejectPromise;
    });
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        navigation={{ mode: "any" }}
        steps={[{ ...steps[0], onEnter: () => pending }, steps[1]]}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Two" }));
    await act(async () => {
      reject(new Error("Stale error"));
    });
    expect(screen.getByText("Two content")).toBeVisible();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled();
  });

  it("reacts to draft requirements and keeps invalid completed steps clickable", async () => {
    const save = jest.fn();
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "valid" }}
        labels={labels}
        navigation={{ mode: "any" }}
        finalStepAction={{
          label: "Save as draft",
          showOnAllSteps: true,
          isDisabled: (data) => !data.value.trim(),
          onClick: save,
        }}
        steps={[
          {
            ...steps[0],
            navigationStatus: (data) =>
              data.value.trim() ? "neutral" : "danger",
            render: ({ data, updateData }) => (
              <input
                aria-label="Value"
                value={data.value}
                onChange={(event) => updateData({ value: event.target.value })}
              />
            ),
          },
          steps[1],
        ]}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Two" });
    const first = screen.getByRole("button", { name: "One" });
    expect(first).toHaveAttribute("data-complete", "true");
    fireEvent.click(first);
    fireEvent.change(screen.getByRole("textbox", { name: "Value" }), {
      target: { value: " " },
    });
    expect(first).toHaveAttribute("data-status", "danger");
    expect(first).toHaveAttribute("data-complete", "false");
    expect(
      screen.getByRole("button", { name: "Save as draft" }),
    ).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Two" }));
    expect(first).toBeEnabled();
    fireEvent.click(first);
    fireEvent.change(screen.getByRole("textbox", { name: "Value" }), {
      target: { value: "Fixed" },
    });
    expect(first).toHaveAttribute("data-status", "success");
    expect(first).toHaveAttribute("data-complete", "true");
    fireEvent.click(screen.getByRole("button", { name: "Save as draft" }));
    expect(save).toHaveBeenCalledWith({ value: "Fixed" }, expect.any(Object));
  });

  it("keeps saving disabled when a mutation is still running in another step", () => {
    const save = jest.fn();
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "Draft" }}
        labels={labels}
        navigation={{ mode: "any" }}
        finalStepAction={{
          label: "Save as draft",
          onClick: save,
          showOnAllSteps: true,
        }}
        steps={[
          {
            id: "first",
            label: "First",
            render: (context) => (
              <button onClick={() => context.setStepLoading(true)}>
                Start mutation
              </button>
            ),
          },
          { id: "review", label: "Review", render: () => null },
        ]}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Start mutation" }));
    fireEvent.click(screen.getByRole("button", { name: "Review" }));
    const button = screen.getByRole("button", { name: "Save as draft" });
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(save).not.toHaveBeenCalled();
  });

  it("marks Save as draft as the pending action only while it runs", async () => {
    let finishSave!: () => void;
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "Draft" }}
        labels={labels}
        finalStepAction={{
          label: "Save as draft",
          onClick: () => new Promise<void>((resolve) => (finishSave = resolve)),
          showOnAllSteps: true,
        }}
        steps={steps}
      />,
    );
    const footer = () => document.querySelector("[data-pending-action]");

    expect(footer()).toHaveAttribute("data-pending-action", "");
    fireEvent.click(screen.getByRole("button", { name: "Save as draft" }));
    expect(footer()).toHaveAttribute("data-pending-action", "final");

    await act(async () => finishSave());
    expect(footer()).toHaveAttribute("data-pending-action", "");
  });

  it("marks Next as the pending action while validation runs, not for step loading", async () => {
    let finishValidate!: () => void;
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "Draft" }}
        labels={labels}
        steps={[
          {
            id: "first",
            label: "First",
            render: (context) => (
              <button onClick={() => context.setStepLoading(true)}>
                Load step data
              </button>
            ),
            validate: () =>
              new Promise<void>((resolve) => (finishValidate = resolve)),
          },
          { id: "review", label: "Review", render: () => null },
        ]}
      />,
    );
    const footer = () => document.querySelector("[data-pending-action]");

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(footer()).toHaveAttribute("data-pending-action", "primary");
    await act(async () => finishValidate());
    expect(footer()).toHaveAttribute("data-pending-action", "");

    // Loading a step starts on its own shows no pending footer action.
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    fireEvent.click(screen.getByRole("button", { name: "Load step data" }));
    expect(footer()).toHaveAttribute("data-pending-action", "");
  });

  it("runs an all-step save without validation or navigation and reconciles returned data", async () => {
    const validate = jest.fn();
    let finish!: () => void;
    const save = jest.fn(async (_data, context) => {
      await new Promise<void>((resolve) => {
        finish = resolve;
      });
      context.updateData({ value: "Saved value" });
    });
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "Draft" }}
        labels={labels}
        navigation={{ mode: "any" }}
        finalStepAction={{
          label: "Save as draft",
          onClick: save,
          showOnAllSteps: true,
        }}
        steps={[
          {
            id: "first",
            label: "First",
            validate,
            render: ({ data }) => <div>{data.value}</div>,
          },
          {
            id: "review",
            label: "Review",
            render: ({ data }) => <div>{data.value}</div>,
          },
        ]}
      />,
    );
    const button = screen.getByRole("button", { name: "Save as draft" });
    fireEvent.click(button);
    fireEvent.click(button);
    expect(save).toHaveBeenCalledTimes(1);
    expect(button).toBeDisabled();
    expect(screen.getByRole("button", { name: "Review" })).toBeDisabled();
    await act(async () => finish());
    expect(await screen.findByText("Saved value")).toBeInTheDocument();
    expect(validate).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "First" })).toHaveAttribute(
      "aria-current",
      "step",
    );
    expect(button).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Review" }));
    expect(screen.getByRole("button", { name: "Save as draft" })).toBeEnabled();
  });

  it("disables the independent final action without blocking previous navigation", () => {
    const save = jest.fn();
    const { rerender } = render(
      <WorkflowStepperTemplate
        activeStepId="three"
        initialData={{ value: "draft" }}
        labels={labels}
        steps={steps}
        finalStepAction={{
          label: "Save for later",
          onClick: save,
          isDisabled: true,
        }}
      />,
    );
    expect(
      screen.getByRole("button", { name: "Save for later" }),
    ).toBeDisabled();
    expect(screen.getByRole("button", { name: "Previous" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Save for later" }));
    expect(save).not.toHaveBeenCalled();
    rerender(
      <WorkflowStepperTemplate
        activeStepId="three"
        initialData={{ value: "draft" }}
        labels={labels}
        steps={steps}
        finalStepAction={{ label: "Save for later", onClick: save }}
      />,
    );
    expect(
      screen.getByRole("button", { name: "Save for later" }),
    ).toBeEnabled();
  });
  it("preserves draft values when edit steps are clicked in any order", () => {
    const validate = jest.fn();
    const onStepChange = jest.fn();
    const editableSteps: typeof steps = steps.map((step) => ({
      ...step,
      validate,
      render: ({ data, updateData }) => (
        <input
          aria-label="Draft value"
          value={data.value}
          onChange={(event) => updateData({ value: event.target.value })}
        />
      ),
    }));
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "Original" }}
        labels={labels}
        mode="edit"
        navigation={{ mode: "any" }}
        onStepChange={onStepChange}
        steps={editableSteps}
      />,
    );
    fireEvent.change(screen.getByRole("textbox", { name: "Draft value" }), {
      target: { value: "Unsaved edit" },
    });
    for (const index of [2, 0, 1, 2]) {
      const step = steps[index];
      const button = screen.getByRole("button", { name: step.label });
      expect(button).toBeEnabled();
      fireEvent.click(button);
      expect(button).toHaveAttribute("aria-current", "step");
      expect(onStepChange).toHaveBeenLastCalledWith(step.id);
      expect(screen.getByRole("textbox", { name: "Draft value" })).toHaveValue(
        "Unsaved edit",
      );
    }
    expect(validate).not.toHaveBeenCalled();
  });

  it("saves current draft data only on the final step, without completing the workflow", async () => {
    let finishSave!: () => void;
    const save = jest.fn(
      () =>
        new Promise<void>((resolve) => {
          finishSave = resolve;
        }),
    );
    const complete = jest.fn();
    render(
      <WorkflowStepperTemplate
        finalStepAction={{ label: "Save for later", onClick: save }}
        initialData={{ value: "Original" }}
        isCompleteDisabled
        labels={labels}
        navigation={{ mode: "any" }}
        onComplete={complete}
        steps={[
          {
            ...steps[0],
            render: ({ data, updateData }) => (
              <input
                aria-label="Draft value"
                value={data.value}
                onChange={(event) => updateData({ value: event.target.value })}
              />
            ),
          },
          steps[1],
        ]}
      />,
    );
    expect(
      screen.queryByRole("button", { name: "Save for later" }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeEnabled();
    fireEvent.change(screen.getByRole("textbox", { name: "Draft value" }), {
      target: { value: "Edited" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    const saveButton = await screen.findByRole("button", {
      name: "Save for later",
    });
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    fireEvent.click(saveButton);
    fireEvent.click(saveButton);
    expect(save).toHaveBeenCalledTimes(1);
    expect(save).toHaveBeenCalledWith(
      { value: "Edited" },
      expect.objectContaining({ updateData: expect.any(Function) }),
    );
    expect(saveButton).toBeDisabled();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "One" })).toBeDisabled();
    await act(async () => finishSave());
    expect(saveButton).toBeEnabled();
    expect(screen.getByRole("button", { name: "Two" })).toHaveAttribute(
      "data-complete",
      "false",
    );
    expect(complete).not.toHaveBeenCalled();
  });

  it("shows secondary action errors and allows retry without losing the draft", async () => {
    const save = jest
      .fn()
      .mockRejectedValueOnce(new Error("Save failed"))
      .mockResolvedValue(undefined);
    render(
      <WorkflowStepperTemplate
        finalStepAction={{ label: "Save for later", onClick: save }}
        initialData={{ value: "Draft" }}
        isCompleteDisabled
        labels={labels}
        steps={[steps[0]]}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Save for later" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Save failed");
    fireEvent.click(screen.getByRole("button", { name: "Save for later" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
    expect(save).toHaveBeenLastCalledWith(
      { value: "Draft" },
      expect.objectContaining({ updateData: expect.any(Function) }),
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Save for later" }),
      ).toBeEnabled(),
    );
  });

  it("opens a controlled step and preserves draft changes across external navigation", () => {
    const editableSteps: typeof steps = [
      {
        id: "one",
        label: "One",
        render: ({ data, updateData }) => (
          <input
            aria-label="Draft value"
            onChange={(event) => updateData({ value: event.target.value })}
            value={data.value}
          />
        ),
      },
      steps[1],
    ];
    const props = { initialData: { value: "" }, labels, steps: editableSteps };
    const { rerender } = render(
      <WorkflowStepperTemplate
        {...props}
        activeStepId="two"
      />,
    );
    expect(screen.getByText("Two content")).toBeInTheDocument();
    rerender(
      <WorkflowStepperTemplate
        {...props}
        activeStepId="one"
      />,
    );
    fireEvent.change(screen.getByRole("textbox", { name: "Draft value" }), {
      target: { value: "Unsaved changes" },
    });
    rerender(
      <WorkflowStepperTemplate
        {...props}
        activeStepId="two"
      />,
    );
    rerender(
      <WorkflowStepperTemplate
        {...props}
        activeStepId="one"
      />,
    );
    expect(screen.getByRole("textbox", { name: "Draft value" })).toHaveValue(
      "Unsaved changes",
    );
  });

  it("reports next, previous, and sidebar navigation to the consumer", async () => {
    const onStepChange = jest.fn();
    render(
      <WorkflowStepperTemplate
        activeStepId="two"
        initialData={{ value: "" }}
        labels={labels}
        navigation={{ mode: "any" }}
        onStepChange={onStepChange}
        steps={steps}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(onStepChange).toHaveBeenLastCalledWith("three"));
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));
    expect(onStepChange).toHaveBeenLastCalledWith("one");
    fireEvent.click(screen.getByRole("button", { name: "Three" }));
    expect(onStepChange).toHaveBeenLastCalledWith("three");
  });

  it("falls back to the first step for an unknown controlled step", () => {
    render(
      <WorkflowStepperTemplate
        activeStepId="unknown"
        initialData={{ value: "" }}
        labels={labels}
        steps={steps}
      />,
    );
    expect(screen.getByText("One content")).toBeInTheDocument();
  });

  it("renders an optional page header above the workflow layout", () => {
    render(
      <WorkflowStepperTemplate
        header={{
          backLink: { href: "/workflows", label: "Back to workflows" },
          description: "Complete each workflow step.",
          title: "Create workflow",
          subtitle: () => <a href="/parent">Parent agent</a>,
        }}
        initialData={{ value: "" }}
        labels={labels}
        steps={steps}
      />,
    );

    expect(
      screen.getByRole("heading", { name: "Create workflow" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Parent agent" })).toHaveAttribute(
      "href",
      "/parent",
    );
    expect(
      screen.getByRole("link", { name: "Back to workflows" }),
    ).toHaveAttribute("href", "/workflows");
    expect(
      screen.getByText("Complete each workflow step."),
    ).toBeInTheDocument();
  });

  it("exposes the configured workflow mode to step components", () => {
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        mode="edit"
        steps={[
          {
            id: "profile",
            label: "Profile",
            render: ({ mode }) => <p>Workflow mode: {mode}</p>,
          },
        ]}
      />,
    );

    expect(screen.getByText("Workflow mode: edit")).toBeInTheDocument();
  });

  it("only allows current and completed steps by default", async () => {
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        steps={steps}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Three" }));
    expect(screen.getByRole("heading", { name: "One" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() =>
      expect(screen.getByRole("heading", { name: "Two" })).toBeInTheDocument(),
    );
    expect(screen.getByRole("button", { name: "One" })).toHaveAttribute(
      "data-complete",
      "true",
    );
    expect(screen.getByRole("button", { name: "One" })).toHaveAttribute(
      "data-status",
      "success",
    );
  });

  it("supports unrestricted and consumer-controlled navigation", () => {
    const { rerender } = render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        navigation={{ mode: "any" }}
        steps={steps}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Three" }));
    expect(screen.getByRole("heading", { name: "Three" })).toBeInTheDocument();

    rerender(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        navigation={{
          canNavigateToStep: (target) => target.id === "two",
          mode: "custom",
        }}
        steps={steps}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Three" }));
    expect(screen.getByRole("heading", { name: "Three" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Two" }));
    expect(screen.getByRole("heading", { name: "Two" })).toBeInTheDocument();
  });

  it("allows the current step in custom mode without a navigation callback", () => {
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        navigation={{ mode: "custom" }}
        steps={steps}
      />,
    );

    expect(screen.getByRole("button", { name: "One" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Two" })).toBeDisabled();
  });

  it("can hide descriptions from the sidebar navigation", () => {
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        showStepDescriptions={false}
        steps={[{ ...steps[0], description: "One navigation description" }]}
      />,
    );

    expect(screen.queryByTestId("step-description-0")).not.toBeInTheDocument();
  });

  it("uses declared warning status in the sidebar navigation", () => {
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        steps={[{ ...steps[0], navigationStatus: "warning" }]}
      />,
    );

    expect(screen.getByRole("button", { name: "One" })).toHaveAttribute(
      "data-status",
      "warning",
    );
  });

  it("navigates to the previous step from the shared footer", async () => {
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        steps={steps}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Two" });
    fireEvent.click(screen.getByRole("button", { name: "Previous" }));

    expect(screen.getByRole("heading", { name: "One" })).toBeInTheDocument();
  });

  it("throws a clear error when no steps are configured", () => {
    const consoleError = jest
      .spyOn(console, "error")
      .mockImplementation(() => undefined);

    expect(() =>
      render(
        <WorkflowStepperTemplate
          initialData={{ value: "" }}
          labels={labels}
          steps={[]}
        />,
      ),
    ).toThrow("WorkflowStepperTemplate requires at least one step.");

    consoleError.mockRestore();
  });

  it("shows an error and lets retry recover", async () => {
    const failingSteps: readonly WorkflowStepDefinition<{ value: string }>[] = [
      {
        ...steps[0],
        onRetry: () => undefined,
        validate: () => {
          throw new Error("Could not save");
        },
      },
      steps[1],
    ];
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        steps={failingSteps}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not save",
    );
    expect(screen.getByRole("button", { name: "One" })).toHaveAttribute(
      "data-status",
      "danger",
    );
    fireEvent.click(screen.getByRole("link", { name: "Retry" }));
    await waitFor(() =>
      expect(screen.queryByRole("alert")).not.toBeInTheDocument(),
    );
  });

  it("lets a step disable Next until its feature requirements are met", () => {
    render(
      <WorkflowStepperTemplate
        initialData={{ value: "" }}
        labels={labels}
        steps={[{ ...steps[0], isNextDisabled: () => true }, steps[1]]}
      />,
    );

    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });
});
