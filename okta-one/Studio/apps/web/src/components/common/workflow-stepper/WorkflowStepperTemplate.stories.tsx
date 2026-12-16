import type { Meta, StoryObj } from "@storybook/nextjs";
import { Subordinate, TextField } from "@okta/odyssey-react-mui";
import { expect, userEvent, within } from "storybook/test";
import { WorkflowStepperTemplate } from "./organisms/WorkflowStepperTemplate";
import { workflowStepperTranslations } from "./translations";
import type { WorkflowStepDefinition, WorkflowStepperLabels } from "./types";

type StoryData = { name: string };

const labels: WorkflowStepperLabels = {
  complete: workflowStepperTranslations.actions.complete(),
  next: workflowStepperTranslations.actions.next(),
  previous: workflowStepperTranslations.actions.previous(),
  retry: workflowStepperTranslations.actions.retry(),
  stepErrorTitle: workflowStepperTranslations.errors.title(),
};

const header = {
  backLink: {
    href: "/",
    label: workflowStepperTranslations.storybook.backLink(),
  },
  description: workflowStepperTranslations.storybook.headerDescription(),
  title: workflowStepperTranslations.storybook.headerTitle(),
};

const steps: readonly WorkflowStepDefinition<StoryData>[] = [
  {
    description: workflowStepperTranslations.storybook.accountDescription(),
    id: "account",
    label: workflowStepperTranslations.storybook.accountLabel(),
    render: () => (
      <Subordinate>
        {workflowStepperTranslations.storybook.accountTemplate()}
      </Subordinate>
    ),
  },
  {
    description: workflowStepperTranslations.storybook.reviewDescription(),
    id: "review",
    label: workflowStepperTranslations.storybook.reviewLabel(),
    render: () => (
      <Subordinate>
        {workflowStepperTranslations.storybook.reviewTemplate()}
      </Subordinate>
    ),
  },
];

const fiveSteps: readonly WorkflowStepDefinition<StoryData>[] = [
  {
    description:
      workflowStepperTranslations.storybook.sourceDefinitionDescription(),
    id: "definition",
    label: workflowStepperTranslations.storybook.sourceDefinitionLabel(),
    render: () => (
      <Subordinate>
        {workflowStepperTranslations.storybook.stepTemplate()}
      </Subordinate>
    ),
  },
  {
    description:
      workflowStepperTranslations.storybook.sourceSystemDescription(),
    id: "source-system",
    label: workflowStepperTranslations.storybook.sourceSystemLabel(),
    render: () => (
      <Subordinate>
        {workflowStepperTranslations.storybook.stepTemplate()}
      </Subordinate>
    ),
  },
  {
    description: workflowStepperTranslations.storybook.accessDescription(),
    id: "access",
    label: workflowStepperTranslations.storybook.accessLabel(),
    render: () => (
      <Subordinate>
        {workflowStepperTranslations.storybook.stepTemplate()}
      </Subordinate>
    ),
  },
  {
    description: workflowStepperTranslations.storybook.ownershipDescription(),
    id: "ownership",
    label: workflowStepperTranslations.storybook.ownershipLabel(),
    render: () => (
      <Subordinate>
        {workflowStepperTranslations.storybook.stepTemplate()}
      </Subordinate>
    ),
  },
  {
    description:
      workflowStepperTranslations.storybook.reviewSubmitDescription(),
    id: "review",
    label: workflowStepperTranslations.storybook.reviewSubmitLabel(),
    render: () => (
      <Subordinate>
        {workflowStepperTranslations.storybook.stepTemplate()}
      </Subordinate>
    ),
  },
];

const meta = {
  component: WorkflowStepperTemplate<StoryData>,
  title: "Common/WorkflowStepperTemplate",
} satisfies Meta<typeof WorkflowStepperTemplate<StoryData>>;

export default meta;

export const Default: StoryObj<typeof meta> = {
  args: { header, initialData: { name: "Demo" }, labels, steps },
};

export const FinalStepSaveAction: StoryObj<typeof meta> = {
  args: {
    activeStepId: "review",
    finalStepAction: {
      label: workflowStepperTranslations.storybook.saveForLater(),
      onClick: async () => {
        await new Promise((resolve) => setTimeout(resolve, 1000));
      },
    },
    header,
    initialData: { name: "Demo" },
    isCompleteDisabled: true,
    labels,
    mode: "edit",
    steps,
  },
};

export const SaveOnEveryStep: StoryObj<typeof meta> = {
  args: {
    ...FinalStepSaveAction.args,
    activeStepId: undefined,
    finalStepAction: {
      ...FinalStepSaveAction.args!.finalStepAction!,
      label: workflowStepperTranslations.storybook.saveAsDraft(),
      showOnAllSteps: true,
    },
  },
};

// The save never resolves, so the story holds the in-progress footer: a spinner
// on Save as draft, every footer button disabled, and "Saving…" announced.
export const SavingInProgress: StoryObj<typeof meta> = {
  args: {
    ...SaveOnEveryStep.args,
    finalStepAction: {
      ...SaveOnEveryStep.args!.finalStepAction!,
      onClick: () => new Promise<void>(() => undefined),
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      canvas.getByRole("button", {
        name: workflowStepperTranslations.storybook.saveAsDraft(),
      }),
    );
    await expect(
      await canvas.findByText(workflowStepperTranslations.actions.working()),
    ).toBeInTheDocument();
  },
};

export const ValidationError: StoryObj<typeof meta> = {
  args: {
    initialData: { name: "Demo" },
    header,
    labels,
    steps: [
      {
        ...steps[0],
        validate: () => {
          throw new Error(workflowStepperTranslations.storybook.errorMessage());
        },
      },
      steps[1],
    ],
  },
};

export const ReactiveDraftRequirements: StoryObj<typeof meta> = {
  args: {
    ...SaveOnEveryStep.args,
    initialData: { name: "" },
    navigation: { mode: "any" },
    finalStepAction: {
      ...SaveOnEveryStep.args!.finalStepAction!,
      isDisabled: (data) => !data.name.trim(),
    },
    steps: [
      {
        ...steps[0],
        navigationStatus: (data) => (data.name.trim() ? "neutral" : "danger"),
        render: ({ data, updateData }) => (
          <TextField
            label={workflowStepperTranslations.storybook.accountLabel()}
            value={data.name}
            onChange={(event) => updateData({ name: event.target.value })}
          />
        ),
      },
      steps[1],
    ],
  },
};

export const UnrestrictedNavigation: StoryObj<typeof meta> = {
  args: {
    initialData: { name: "Demo" },
    header,
    labels,
    navigation: { mode: "any" },
    steps,
  },
};

export const DisabledNext: StoryObj<typeof meta> = {
  args: {
    header,
    initialData: { name: "Demo" },
    labels,
    steps: [{ ...steps[0], isNextDisabled: () => true }, steps[1]],
  },
};

export const FiveSteps: StoryObj<typeof meta> = {
  args: {
    header,
    initialData: { name: "Demo" },
    labels,
    steps: fiveSteps,
  },
};

export const RetryRecovery: StoryObj<typeof meta> = {
  args: {
    initialData: { name: "Demo" },
    header,
    labels,
    steps: [
      {
        ...steps[0],
        onRetry: () => undefined,
        validate: () => {
          throw new Error(workflowStepperTranslations.storybook.errorMessage());
        },
      },
      steps[1],
    ],
  },
};
