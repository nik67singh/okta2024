import { translate } from "@/locales/translator";

export const datasetPickerText = {
  title: () => translate("studio.evalNew.datasetPicker.title"),
  description: () => translate("studio.evalNew.datasetPicker.description"),
  confirm: () => translate("studio.evalNew.datasetPicker.confirm"),
  update: () => translate("studio.evalNew.datasetPicker.update"),
  updateLabel: () => translate("studio.evalNew.datasetPicker.updateLabel"),
  close: () => translate("studio.evalNew.datasetPicker.close"),
  loading: () => translate("studio.evalNew.datasetPicker.loading"),
  error: () => translate("studio.evalNew.datasetPicker.error"),
  missing: () => translate("studio.evalNew.datasetPicker.missing"),
  template: () => translate("studio.evalNew.datasetPicker.template"),
  retry: () => translate("studio.expertAgents.drawer.retry"),
  search: () => translate("studio.evalNew.search"),
  upload: () => translate("studio.evalNew.upload.title"),
  myDatasets: () => translate("studio.evalNew.filters.myDatasets"),
  placeholder: () => translate("studio.evalNew.missing"),
  empty: () => translate("studio.evalNew.empty.title"),
  noResults: () => translate("studio.evalNew.noResults.title"),
  column: (
    key: "name" | "description" | "questions" | "uploadedBy" | "lastUpdated",
  ) => translate(`studio.evalNew.columns.${key}`),
};
