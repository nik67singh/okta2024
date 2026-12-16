import { translate } from "@/locales/translator";

export const workflowStepperTranslations = {
  actions: {
    complete: () => translate("studio.workflowStepper.actions.complete"),
    next: () => translate("studio.workflowStepper.actions.next"),
    previous: () => translate("studio.workflowStepper.actions.previous"),
    retry: () => translate("studio.workflowStepper.actions.retry"),
    working: () => translate("studio.workflowStepper.actions.working"),
  },
  errors: {
    title: () => translate("studio.workflowStepper.errors.title"),
  },
  storybook: {
    saveForLater: () =>
      translate("studio.storybook.workflowStepper.saveForLater"),
    saveAsDraft: () =>
      translate("studio.storybook.workflowStepper.saveAsDraft"),
    backLink: () => translate("studio.storybook.workflowStepper.backLink"),
    accountDescription: () =>
      translate("studio.storybook.workflowStepper.accountDescription"),
    accountLabel: () =>
      translate("studio.storybook.workflowStepper.accountLabel"),
    accountTemplate: () =>
      translate("studio.storybook.workflowStepper.accountTemplate"),
    accessDescription: () =>
      translate("studio.storybook.workflowStepper.accessDescription"),
    accessLabel: () =>
      translate("studio.storybook.workflowStepper.accessLabel"),
    ownershipDescription: () =>
      translate("studio.storybook.workflowStepper.ownershipDescription"),
    ownershipLabel: () =>
      translate("studio.storybook.workflowStepper.ownershipLabel"),
    reviewSubmitDescription: () =>
      translate("studio.storybook.workflowStepper.reviewSubmitDescription"),
    reviewSubmitLabel: () =>
      translate("studio.storybook.workflowStepper.reviewSubmitLabel"),
    sourceDefinitionDescription: () =>
      translate("studio.storybook.workflowStepper.sourceDefinitionDescription"),
    sourceDefinitionLabel: () =>
      translate("studio.storybook.workflowStepper.sourceDefinitionLabel"),
    sourceSystemDescription: () =>
      translate("studio.storybook.workflowStepper.sourceSystemDescription"),
    sourceSystemLabel: () =>
      translate("studio.storybook.workflowStepper.sourceSystemLabel"),
    headerDescription: () =>
      translate("studio.storybook.workflowStepper.headerDescription"),
    headerTitle: () =>
      translate("studio.storybook.workflowStepper.headerTitle"),
    errorMessage: () =>
      translate("studio.storybook.workflowStepper.errorMessage"),
    reviewDescription: () =>
      translate("studio.storybook.workflowStepper.reviewDescription"),
    reviewLabel: () =>
      translate("studio.storybook.workflowStepper.reviewLabel"),
    reviewTemplate: () =>
      translate("studio.storybook.workflowStepper.reviewTemplate"),
    stepTemplate: () =>
      translate("studio.storybook.workflowStepper.stepTemplate"),
  },
} as const;
