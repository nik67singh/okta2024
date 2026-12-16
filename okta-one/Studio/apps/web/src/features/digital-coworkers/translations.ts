import { translate } from "@/locales/translator";

const keys = {
  description: "studio.digitalCoworkers.description",
  emptyDescription: "studio.digitalCoworkers.empty.description",
  emptyTitle: "studio.digitalCoworkers.empty.title",
  errorDescription: "studio.digitalCoworkers.error.description",
  errorRetry: "studio.digitalCoworkers.error.retry",
  errorTitle: "studio.digitalCoworkers.error.title",
  loadingTitle: "studio.digitalCoworkers.loadingTitle",
  loadingLabel: "studio.digitalCoworkers.loadingLabel",
  loadingCardDescription: "studio.digitalCoworkers.loadingCardDescription",
  loadingCardTitle: "studio.digitalCoworkers.loadingCardTitle",
  pending: "studio.digitalCoworkers.pending",
  skill: "studio.digitalCoworkers.skill",
  skills: "studio.digitalCoworkers.skills",
  title: "studio.digitalCoworkers.title",
  addButton: "studio.digitalCoworkers.admin.addButton",
} as const;

export const digitalCoworkerTranslations = {
  description: () => translate(keys.description),
  emptyDescription: () => translate(keys.emptyDescription),
  emptyTitle: () => translate(keys.emptyTitle),
  errorDescription: () => translate(keys.errorDescription),
  errorRetry: () => translate(keys.errorRetry),
  errorTitle: () => translate(keys.errorTitle),
  loadingTitle: () => translate(keys.loadingTitle),
  loadingLabel: () => translate(keys.loadingLabel),
  loadingCardDescription: () => translate(keys.loadingCardDescription),
  loadingCardTitle: () => translate(keys.loadingCardTitle),
  pending: () => translate(keys.pending),
  skillCount: (count: number) =>
    translate(count === 1 ? keys.skill : keys.skills, { count }),
  title: (count: number) => translate(keys.title, { count }),
  addButton: () => translate(keys.addButton),
  addTitle: () => translate("studio.digitalCoworkers.admin.addTitle"),
  cancel: () => translate("studio.digitalCoworkers.admin.cancel"),
  created: (name: string) =>
    translate("studio.digitalCoworkers.admin.created", { name }),
  editTitle: () => translate("studio.digitalCoworkers.admin.editTitle"),
  formCapabilities: () =>
    translate("studio.digitalCoworkers.admin.form.capabilities"),
  formCapabilitiesHint: () =>
    translate("studio.digitalCoworkers.admin.form.capabilitiesHint"),
  formCapabilitiesPlaceholder: () =>
    translate("studio.digitalCoworkers.admin.form.capabilitiesPlaceholder"),
  formCapabilitiesTooltip: () =>
    translate("studio.digitalCoworkers.admin.form.capabilitiesTooltip"),
  formCapabilitiesLimit: () =>
    translate("studio.digitalCoworkers.admin.form.capabilitiesLimit"),
  formCategoryName: () =>
    translate("studio.digitalCoworkers.admin.form.categoryName"),
  formCategoryNamePlaceholder: () =>
    translate("studio.digitalCoworkers.admin.form.categoryNamePlaceholder"),
  formCategoryNameTooltip: () =>
    translate("studio.digitalCoworkers.admin.form.categoryNameTooltip"),
  formCategoryPlaceholder: () =>
    translate("studio.digitalCoworkers.admin.form.categoryPlaceholder"),
  formDisplayName: () =>
    translate("studio.digitalCoworkers.admin.form.displayName"),
  formDisplayNamePlaceholder: () =>
    translate("studio.digitalCoworkers.admin.form.displayNamePlaceholder"),
  formDisplayNameTooltip: () =>
    translate("studio.digitalCoworkers.admin.form.displayNameTooltip"),
  formDisplayOrder: () =>
    translate("studio.digitalCoworkers.admin.form.displayOrder"),
  formDisplayOrderPlaceholder: () =>
    translate("studio.digitalCoworkers.admin.form.displayOrderPlaceholder"),
  formDisplayOrderTooltip: () =>
    translate("studio.digitalCoworkers.admin.form.displayOrderTooltip"),
  formLogo: () => translate("studio.digitalCoworkers.admin.form.logo"),
  formLogoHint: () => translate("studio.digitalCoworkers.admin.form.logoHint"),
  formLogoTooltip: () =>
    translate("studio.digitalCoworkers.admin.form.logoTooltip"),
  formSlug: () => translate("studio.digitalCoworkers.admin.form.slug"),
  formSlugPlaceholder: () =>
    translate("studio.digitalCoworkers.admin.form.slugPlaceholder"),
  formSlugTooltip: () =>
    translate("studio.digitalCoworkers.admin.form.slugTooltip"),
  formStatus: () => translate("studio.digitalCoworkers.admin.form.status"),
  formStatusTooltip: () =>
    translate("studio.digitalCoworkers.admin.form.statusTooltip"),
  formSubtitle: () => translate("studio.digitalCoworkers.admin.form.subtitle"),
  formSubtitlePlaceholder: () =>
    translate("studio.digitalCoworkers.admin.form.subtitlePlaceholder"),
  formSubtitleTooltip: () =>
    translate("studio.digitalCoworkers.admin.form.subtitleTooltip"),
  previewName: () => translate("studio.digitalCoworkers.admin.preview.name"),
  previewSkillCount: () =>
    translate("studio.digitalCoworkers.admin.preview.skillCount"),
  previewTitle: () => translate("studio.digitalCoworkers.admin.preview.title"),
  save: () => translate("studio.digitalCoworkers.admin.save"),
  saveError: () => translate("studio.digitalCoworkers.admin.saveError"),
  saveErrorTitle: () =>
    translate("studio.digitalCoworkers.admin.saveErrorTitle"),
  saving: () => translate("studio.digitalCoworkers.admin.saving"),
  statusActive: () => translate("studio.digitalCoworkers.admin.status.active"),
  statusDisabled: () =>
    translate("studio.digitalCoworkers.admin.status.disabled"),
  statusPending: () =>
    translate("studio.digitalCoworkers.admin.status.pending"),
  updated: (name: string) =>
    translate("studio.digitalCoworkers.admin.updated", { name }),
};
