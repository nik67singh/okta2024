import { translate } from "@/locales/translator";

export const listingStorybookTranslations = {
  actions: {
    archiveSelected: () =>
      translate("studio.storybook.listing.actions.archiveSelected"),
    deactivateExpertAgent: () =>
      translate("studio.storybook.listing.actions.deactivateExpertAgent"),
    editExpertAgent: () =>
      translate("studio.storybook.listing.actions.editExpertAgent"),
    evalTesting: () =>
      translate("studio.storybook.listing.actions.evalTesting"),
    exportSelected: () =>
      translate("studio.storybook.listing.actions.exportSelected"),
    open: (name: string) =>
      translate("studio.storybook.listing.actions.open", { name }),
    playWithAgent: () =>
      translate("studio.storybook.listing.actions.playWithAgent"),
    startExpertAgent: () =>
      translate("studio.storybook.listing.actions.startExpertAgent"),
  },
  columns: {
    category: () => translate("studio.storybook.listing.columns.category"),
    collection: () => translate("studio.storybook.listing.columns.collection"),
    description: () =>
      translate("studio.storybook.listing.columns.description"),
    lastEdited: () => translate("studio.storybook.listing.columns.lastEdited"),
    name: () => translate("studio.storybook.listing.columns.name"),
    owner: () => translate("studio.storybook.listing.columns.owner"),
    status: () => translate("studio.storybook.listing.columns.status"),
  },
  common: {
    notAvailable: () =>
      translate("studio.storybook.listing.common.notAvailable"),
  },
  docs: {
    componentDescription: () =>
      translate("studio.storybook.listing.docs.componentDescription"),
  },
  empty: {
    description: () => translate("studio.storybook.listing.empty.description"),
    title: () => translate("studio.storybook.listing.empty.title"),
  },
  error: {
    description: () => translate("studio.storybook.listing.error.description"),
    title: () => translate("studio.storybook.listing.error.title"),
  },
  filters: {
    category: () => translate("studio.storybook.listing.filters.category"),
    status: () => translate("studio.storybook.listing.filters.status"),
  },
  issues: {
    missingConfiguration: () =>
      translate("studio.storybook.listing.issues.missingConfiguration"),
    noWarnings: () => translate("studio.storybook.listing.issues.noWarnings"),
    reviewGuardrails: () =>
      translate("studio.storybook.listing.issues.reviewGuardrails"),
  },
  noResults: {
    description: () =>
      translate("studio.storybook.listing.noResults.description"),
    title: () => translate("studio.storybook.listing.noResults.title"),
  },
  notices: {
    error: () => translate("studio.storybook.listing.notices.error"),
    success: () => translate("studio.storybook.listing.notices.success"),
    warning: () => translate("studio.storybook.listing.notices.warning"),
  },
  page: {
    description: () => translate("studio.storybook.listing.page.description"),
    searchLabel: () => translate("studio.storybook.listing.page.searchLabel"),
    tabDescription: () =>
      translate("studio.storybook.listing.page.tabDescription"),
    title: () => translate("studio.storybook.listing.page.title"),
  },
  status: {
    active: () => translate("studio.storybook.listing.status.active"),
    archived: () => translate("studio.storybook.listing.status.archived"),
    draft: () => translate("studio.storybook.listing.status.draft"),
  },
  tabs: {
    allAgents: () => translate("studio.storybook.listing.tabs.allAgents"),
    drafts: () => translate("studio.storybook.listing.tabs.drafts"),
  },
} as const;
