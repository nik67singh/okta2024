import { translate as t } from "@/locales/translator";
import type { EvalMethod } from "@/types/studio-status";
import type { StartError } from "./useStartExperiment";
import {
  READY_ROUTING_MIN,
  READY_CORRECTNESS_MIN,
  READY_HALLUCINATION_MAX,
} from "@/features/test/eval-insights";

export const newExperimentText = {
  picker: {
    title: () => t("studio.evalNew.agentPicker.title"),
    description: () => t("studio.evalNew.agentPicker.description"),
    routing: () => t("studio.evalNew.agentPicker.routing"),
    routingHint: () => t("studio.evalNew.agentPicker.routingHint"),
    allActive: () => t("studio.evalNew.agentPicker.allActive"),
    viewAll: () => t("studio.evalNew.agentPicker.viewAll"),
    showLess: () => t("studio.evalNew.agentPicker.showLess"),
    selected: (count: number) =>
      t("studio.evalNew.agentPicker.selected", { count }),
    selectedAgent: (name: string, category: string) =>
      t("studio.evalNew.agentPicker.selectedAgent", { name, category }),
    counterparts: (names: string[]) =>
      t("studio.evalNew.agentPicker.counterparts", {
        names: names.join(", "),
      }),
    confirm: () => t("studio.evalNew.agentPicker.confirm"),
    close: () => t("studio.evalNew.agentPicker.close"),
    loading: () => t("studio.evalNew.agentPicker.loading"),
    error: () => t("studio.evalNew.agentPicker.error"),
  },
  title: () => t("studio.evalNew.newExperiment"),
  description: () => t("studio.evalNew.newExperimentPage.description"),
  back: () => t("studio.evalNew.newExperimentPage.back"),
  descriptionLabel: () =>
    t("studio.evalNew.newExperimentPage.descriptionLabel"),
  descriptionPlaceholder: () =>
    t("studio.evalNew.newExperimentPage.descriptionPlaceholder"),
  descriptionUnavailable: () =>
    t("studio.evalNew.newExperimentPage.descriptionUnavailable"),
  accessLoading: () => t("studio.evalNew.newExperimentPage.accessLoading"),
  accessError: () => t("studio.evalNew.newExperimentPage.accessError"),
  accessDenied: () => t("studio.evalNew.newExperimentPage.accessDenied"),
  refreshAccess: () => t("studio.evalNew.newExperimentPage.refreshAccess"),
  dismissError: () => t("studio.evalNew.newExperimentPage.dismissError"),
  submissionError: (error: StartError) =>
    t(`studio.evalNew.newExperimentPage.errors.${error}`),
  metrics: () => t("studio.evalNew.newExperimentPage.metrics"),
  metricsPlaceholder: () =>
    t("studio.evalNew.newExperimentPage.metricsPlaceholder"),
  metricsHint: () =>
    t("studio.evalNew.newExperimentPage.metricsHint", {
      routing: READY_ROUTING_MIN * 100,
      correctness: READY_CORRECTNESS_MIN * 100,
      hallucination: READY_HALLUCINATION_MAX * 100,
    }),
  hitlHint: () => t("studio.evalNew.newExperimentPage.hitlHint"),
  method: (method: EvalMethod) =>
    t(`studio.evalNew.newExperimentPage.methods.${method}`),
  agents: () => t("studio.evalNew.newExperimentPage.agents"),
  agentsHint: () => t("studio.evalNew.newExperimentPage.agentsHint"),
  agentsFromDatasetHint: () =>
    t("studio.evalNew.newExperimentPage.agentsFromDatasetHint"),
  agentOption: (name: string, category: string) =>
    t("studio.evalNew.newExperimentPage.agentOption", { name, category }),
  expectedLoading: () => t("studio.evalNew.newExperimentPage.expectedLoading"),
  expectedError: () => t("studio.evalNew.newExperimentPage.expectedError"),
  missingAgents: (names: string[]) =>
    t("studio.evalNew.newExperimentPage.missingAgents", {
      names: names.join(", "),
    }),
  dataset: () => t("studio.evalNew.newExperimentPage.dataset"),
  datasetAndAgents: () =>
    t("studio.evalNew.newExperimentPage.datasetAndAgents"),
  datasetAndAgentsHint: () =>
    t("studio.evalNew.newExperimentPage.datasetAndAgentsHint"),
  datasetHint: () => t("studio.evalNew.newExperimentPage.datasetHint"),
  select: () => t("studio.evalNew.newExperimentPage.select"),
  selectAgents: () => t("studio.evalNew.newExperimentPage.selectAgents"),
  update: () => t("studio.evalNew.datasetPicker.update"),
  updateAgents: () => t("studio.evalNew.newExperimentPage.updateAgents"),
  selectDataset: () => t("studio.evalNew.newExperimentPage.selectDataset"),
  start: () => t("studio.evalNew.newExperimentPage.start"),
  starting: () => t("studio.evalNew.newExperimentPage.starting"),
  startError: () => t("studio.evalNew.newExperimentPage.startError"),
  runTitle: () => t("studio.evalNew.newExperimentPage.runTitle"),
  running: () => t("studio.evalNew.newExperimentPage.running"),
  runningNotice: () => t("studio.evalNew.newExperimentPage.runningNotice"),
  cancelRun: () => t("studio.evalNew.datasetDetail.cancel"),
  cancelling: () => t("studio.evalNew.datasetDetail.cancelling"),
  cancelError: () => t("studio.evalNew.datasetDetail.cancelError"),
  completed: () => t("studio.evalNew.newExperimentPage.completed"),
  failed: () => t("studio.evalNew.newExperimentPage.failed"),
  cancelled: () => t("studio.evalNew.newExperimentPage.cancelled"),
  statusError: () => t("studio.evalNew.newExperimentPage.statusError"),
  retry: () => t("studio.evalNew.newExperimentPage.retry"),
  progress: (completed: number, total: number) =>
    t("studio.evalNew.newExperimentPage.progress", { completed, total }),
  cancel: () => t("studio.evalNew.cancel"),
};
