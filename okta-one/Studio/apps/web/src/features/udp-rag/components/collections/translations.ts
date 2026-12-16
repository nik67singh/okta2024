import type { OwnershipCopy } from "@/components/common/ownership/types";
import { translate } from "@/locales/translator";

export const collectionTranslations = {
  loadError: {
    description: () =>
      translate("studio.udpRag.collections.editNew.loadError.description"),
    title: () => translate("studio.udpRag.collections.editNew.loadError.title"),
  },
  loading: {
    collection: () => translate("studio.udpRag.collections.editNew.loading"),
    // Same wording as the data source editor, so reuse its key.
    profile: () => translate("studio.rag.editor.loading.profile"),
  },
  actions: {
    createCollection: () =>
      translate("studio.udpRag.collections.createNew.actions.createCollection"),
    editCollection: () =>
      translate("studio.udpRag.collections.editNew.actions.editCollection"),
    saveAsDraft: () =>
      translate("studio.udpRag.collections.createNew.actions.saveAsDraft"),
    saving: () => translate("studio.workflowStepper.actions.working"),
  },
  dataSources: {
    columns: {
      contentStatus: () =>
        translate(
          "studio.udpRag.collections.createNew.dataSources.columns.contentStatus",
        ),
      description: () =>
        translate(
          "studio.udpRag.collections.createNew.dataSources.columns.description",
        ),
      lastUpdated: () =>
        translate(
          "studio.udpRag.collections.createNew.dataSources.columns.lastUpdated",
        ),
      name: () =>
        translate(
          "studio.udpRag.collections.createNew.dataSources.columns.name",
        ),
      owner: () =>
        translate(
          "studio.udpRag.collections.createNew.dataSources.columns.owner",
        ),
      source: () =>
        translate(
          "studio.udpRag.collections.createNew.dataSources.columns.source",
        ),
      status: () =>
        translate(
          "studio.udpRag.collections.createNew.dataSources.columns.status",
        ),
    },
    common: {
      notAvailable: () =>
        translate(
          "studio.udpRag.collections.createNew.dataSources.common.notAvailable",
        ),
    },
    dataSourcesDescription: () =>
      translate(
        "studio.udpRag.collections.createNew.dataSources.dataSourcesDescription",
      ),
    dataSourcesTitle: (count: number) =>
      translate(
        "studio.udpRag.collections.createNew.dataSources.dataSourcesTitle",
        { count: String(count) },
      ),
    dismissError: () =>
      translate("studio.udpRag.collections.createNew.dataSources.dismissError"),
    empty: () =>
      translate("studio.udpRag.collections.createNew.dataSources.empty"),
    error: () =>
      translate("studio.udpRag.collections.createNew.dataSources.error"),
    search: () =>
      translate("studio.udpRag.collections.createNew.dataSources.search"),
    selectRow: (name: string) =>
      translate("studio.udpRag.collections.createNew.dataSources.selectRow", {
        name,
      }),
  },
  fields: {
    description: () =>
      translate("studio.udpRag.collections.createNew.fields.description"),
    name: () => translate("studio.udpRag.collections.createNew.fields.name"),
  },
  owners: {
    add: () => translate("studio.udpRag.collections.createNew.owners.add"),
    addDescription: () =>
      translate("studio.udpRag.collections.createNew.owners.addDescription"),
    addOwners: () =>
      translate("studio.udpRag.collections.createNew.owners.addOwners"),
    addTitle: () =>
      translate("studio.udpRag.collections.createNew.owners.addTitle"),
    cancel: () =>
      translate("studio.udpRag.collections.createNew.owners.cancel"),
    description: () =>
      translate("studio.udpRag.collections.createNew.owners.description"),
    lookupError: () =>
      translate("studio.udpRag.collections.createNew.owners.lookupError"),
    lookupLabel: () =>
      translate("studio.udpRag.collections.createNew.owners.lookupLabel"),
    noUsers: () =>
      translate("studio.udpRag.collections.createNew.owners.noUsers"),
    retry: () => translate("studio.udpRag.collections.createNew.owners.retry"),
    searchPrompt: () =>
      translate("studio.udpRag.collections.createNew.owners.searchPrompt"),
    searching: () =>
      translate("studio.udpRag.collections.createNew.owners.searching"),
    title: () => translate("studio.udpRag.collections.createNew.owners.title"),
    added: ({ email, name }: { email: string; name: string }) =>
      translate("studio.udpRag.collections.createNew.owners.added", {
        email,
        name,
      }),
    addedMultiple: (count: number) =>
      translate("studio.udpRag.collections.createNew.owners.addedMultiple", {
        count: String(count),
      }),
    removed: ({ email, name }: { email: string; name: string }) =>
      translate("studio.udpRag.collections.createNew.owners.removed", {
        email,
        name,
      }),
    removedMultiple: (count: number) =>
      translate("studio.udpRag.collections.createNew.owners.removedMultiple", {
        count: String(count),
      }),
    columns: {
      email: () =>
        translate("studio.udpRag.collections.createNew.owners.columns.email"),
      name: () =>
        translate("studio.udpRag.collections.createNew.owners.columns.name"),
    },
    dismissSuccess: () =>
      translate("studio.udpRag.collections.createNew.owners.dismissSuccess"),
    ownersDescription: () =>
      translate("studio.udpRag.collections.createNew.owners.ownersDescription"),
    ownersTitle: (count: number) =>
      translate("studio.udpRag.collections.createNew.owners.ownersTitle", {
        count: String(count),
      }),
    primary: () =>
      translate("studio.udpRag.collections.createNew.owners.primary"),
    remove: () =>
      translate("studio.udpRag.collections.createNew.owners.remove"),
    removeOwner: (name: string) =>
      translate("studio.udpRag.collections.createNew.owners.removeOwner", {
        name,
      }),
    search: () =>
      translate("studio.udpRag.collections.createNew.owners.search"),
  } satisfies OwnershipCopy,
  placeholders: {
    description: () =>
      translate("studio.udpRag.collections.createNew.placeholders.description"),
    name: () =>
      translate("studio.udpRag.collections.createNew.placeholders.name"),
  },
  // The back link reads the same in both modes; description and heading differ.
  title: {
    backLink: () =>
      translate("studio.udpRag.collections.createNew.title.backLink"),
    description: (isEdit = false) =>
      translate(
        isEdit
          ? "studio.udpRag.collections.editNew.title.description"
          : "studio.udpRag.collections.createNew.title.description",
      ),
    heading: (isEdit = false) =>
      translate(
        isEdit
          ? "studio.udpRag.collections.editNew.title.heading"
          : "studio.udpRag.collections.createNew.title.heading",
      ),
    lockedNotice: () =>
      translate("studio.udpRag.collections.createNew.title.lockedNotice"),
  },
  toasts: {
    createError: () =>
      translate("studio.udpRag.collections.createNew.toasts.createError"),
    draftError: () =>
      translate("studio.udpRag.collections.createNew.toasts.draftError"),
    submitError: () =>
      translate("studio.udpRag.collections.editNew.toasts.submitError"),
  },
  validation: {
    description: () =>
      translate("studio.udpRag.collections.createNew.validation.description"),
    name: () =>
      translate("studio.udpRag.collections.createNew.validation.name"),
    owners: () =>
      translate("studio.udpRag.collections.createNew.validation.owners"),
  },
} as const;
