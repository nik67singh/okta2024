import { translate } from "@/locales/translator";

export const dataSourceEditorTranslations = {
  rejectedBanner: {
    title: () => translate("studio.rag.editor.rejectedBanner.title"),
    reasonLabel: () =>
      translate("studio.rag.editor.rejectedBanner.reasonLabel"),
    noReason: () => translate("studio.rag.editor.rejectedBanner.noReason"),
    resubmitHint: () =>
      translate("studio.rag.editor.rejectedBanner.resubmitHint"),
  },
  readOnlyBanner: {
    title: () => translate("studio.rag.editor.readOnlyBanner.title"),
    description: () =>
      translate("studio.rag.editor.readOnlyBanner.description"),
  },
  title: {
    add: () => translate("studio.rag.editor.title.add"),
    edit: () => translate("studio.rag.editor.title.edit"),
    addDescription: () => translate("studio.rag.editor.title.addDescription"),
    editDescription: () => translate("studio.rag.editor.title.editDescription"),
    backLink: () => translate("studio.rag.editor.title.backLink"),
  },
  loading: {
    profile: () => translate("studio.rag.editor.loading.profile"),
    dataSource: () => translate("studio.rag.editor.loading.dataSource"),
  },
  loadError: {
    description: () => translate("studio.rag.editor.loadError.description"),
    title: () => translate("studio.rag.editor.loadError.title"),
  },
  errors: {
    profileLoad: () => translate("studio.rag.editor.errors.profileLoad"),
    pickSourceSystem: () =>
      translate("studio.rag.editor.errors.pickSourceSystem"),
    saveDraft: () => translate("studio.rag.editor.errors.saveDraft"),
    createDataSource: () =>
      translate("studio.rag.editor.errors.createDataSource"),
    updateDataSource: () =>
      translate("studio.rag.editor.errors.updateDataSource"),
    submit: () => translate("studio.rag.editor.errors.submit"),
    stepValidation: () => translate("studio.rag.editor.errors.stepValidation"),
  },
  toasts: {
    draftSaved: () => translate("studio.rag.editor.toasts.draftSaved"),
  },
  actions: {
    saveDraft: () => translate("studio.rag.editor.actions.saveDraft"),
    submitForReview: () =>
      translate("studio.rag.editor.actions.submitForReview"),
  },
  steps: {
    defineData: () => translate("studio.rag.editor.steps.defineData"),
    defineDataDescription: () =>
      translate("studio.rag.editor.steps.defineDataDescription"),
    sourceSystem: () => translate("studio.rag.editor.steps.sourceSystem"),
    sourceSystemDescription: () =>
      translate("studio.rag.editor.steps.sourceSystemDescription"),
    configureDataAccess: () =>
      translate("studio.rag.editor.steps.configureDataAccess"),
    configureDataAccessDescription: () =>
      translate("studio.rag.editor.steps.configureDataAccessDescription"),
    configureDataAccessEmpty: () =>
      translate("studio.rag.editor.steps.configureDataAccessEmpty"),
    classification: () => translate("studio.rag.editor.steps.classification"),
    classificationDescription: () =>
      translate("studio.rag.editor.steps.classificationDescription"),
    dataOwnership: () => translate("studio.rag.editor.steps.dataOwnership"),
    dataOwnershipDescription: () =>
      translate("studio.rag.editor.steps.dataOwnershipDescription"),
    review: () => translate("studio.rag.editor.steps.review"),
  },
  define: {
    nameLabel: () => translate("studio.rag.editor.define.nameLabel"),
    namePlaceholder: () =>
      translate("studio.rag.editor.define.namePlaceholder"),
    nameRequired: () => translate("studio.rag.editor.define.nameRequired"),
    descriptionLabel: () =>
      translate("studio.rag.editor.define.descriptionLabel"),
    descriptionPlaceholder: () =>
      translate("studio.rag.editor.define.descriptionPlaceholder"),
  },
  source: {
    typeLabel: () => translate("studio.rag.editor.source.typeLabel"),
    typePlaceholder: () =>
      translate("studio.rag.editor.source.typePlaceholder"),
    atLeastOne: (fields: string) =>
      translate("studio.rag.editor.source.atLeastOne", { fields }),
    typeRequired: () => translate("studio.rag.editor.source.typeRequired"),
    connectorUnavailable: () =>
      translate("studio.rag.editor.source.connectorUnavailable"),
    configRequired: () => translate("studio.rag.editor.source.configRequired"),
    noSystems: () => translate("studio.rag.editor.source.noSystems"),
    loadingSystems: () => translate("studio.rag.editor.source.loadingSystems"),
    configurationTitle: (label: string) =>
      translate("studio.rag.editor.source.configurationTitle", { label }),
    connectorInformation: () =>
      translate("studio.rag.editor.source.connectorInformation"),
    configuration: () => translate("studio.rag.editor.source.configuration"),
    loadingSchema: () => translate("studio.rag.editor.source.loadingSchema"),
    checkboxYes: () => translate("studio.rag.editor.source.checkboxYes"),
    sourceNameLabel: () =>
      translate("studio.rag.editor.source.sourceNameLabel"),
    sourceNameHint: () => translate("studio.rag.editor.source.sourceNameHint"),
    metadataTitle: () => translate("studio.rag.editor.source.metadataTitle"),
    metadataDescription: () =>
      translate("studio.rag.editor.source.metadataDescription"),
    exclusionLabel: () => translate("studio.rag.editor.source.exclusionLabel"),
    exclusionPlaceholder: () =>
      translate("studio.rag.editor.source.exclusionPlaceholder"),
    exclusionHint: () => translate("studio.rag.editor.source.exclusionHint"),
    removeExclusion: (pattern: string) =>
      translate("studio.rag.editor.source.removeExclusion", { pattern }),
    tagLabel: () => translate("studio.rag.editor.source.tagLabel"),
    tagPlaceholder: () => translate("studio.rag.editor.source.tagPlaceholder"),
    tagHint: () => translate("studio.rag.editor.source.tagHint"),
    removeTag: (tag: string) =>
      translate("studio.rag.editor.source.removeTag", { tag }),
    addItem: () => translate("studio.rag.editor.source.addItem"),
    uploadCsv: () => translate("studio.rag.editor.source.uploadCsv"),
    detailsLink: () => translate("studio.rag.editor.source.detailsLink"),
    connectorHint: (label: string) =>
      translate("studio.rag.editor.source.connectorHint", { label }),
    notConfigured: () => translate("studio.rag.editor.source.notConfigured"),
    detailsTitle: (label: string) =>
      translate("studio.rag.editor.source.detailsTitle", { label }),
  },
  classification: {
    label: () => translate("studio.rag.editor.classification.label"),
    required: () => translate("studio.rag.editor.classification.required"),
    piiLabel: () => translate("studio.rag.editor.classification.piiLabel"),
    aiReadinessTitle: () =>
      translate("studio.rag.editor.classification.aiReadinessTitle"),
    aiReadinessBody: () =>
      translate("studio.rag.editor.classification.aiReadinessBody"),
    importantTitle: () =>
      translate("studio.rag.editor.classification.importantTitle"),
    importantBody: () =>
      translate("studio.rag.editor.classification.importantBody"),
    level: (value: string) =>
      translate(`studio.rag.editor.classification.levels.${value}`),
    levelDescription: (value: string) =>
      translate(`studio.rag.editor.classification.levels.${value}_description`),
    optionLabel: (value: string) =>
      translate(`studio.rag.editor.classification.options.${value}`),
    optionDescription: (value: string) =>
      translate(`studio.rag.editor.classification.optionDescription.${value}`),
    piiPolicyLabel: (value: string) =>
      translate(`studio.rag.editor.classification.pii.${value}`),
    piiPolicyDescription: (value: string) =>
      translate(`studio.rag.editor.classification.piiDescription.${value}`),
  },
  ownership: {
    required: () => translate("studio.rag.editor.ownership.required"),
    addHelp: () => translate("studio.rag.editor.ownership.addHelp"),
    description: () => translate("studio.rag.editor.ownership.description"),
    title: () => translate("studio.rag.editor.ownership.title"),
    ownersTitle: (count: number) =>
      translate("studio.rag.editor.ownership.ownersTitle", { count }),
    ownersDescription: () =>
      translate("studio.rag.editor.ownership.ownersDescription"),
    add: () => translate("studio.rag.editor.ownership.add"),
    addTitle: () => translate("studio.rag.editor.ownership.addTitle"),
    addDescription: () =>
      translate("studio.rag.editor.ownership.addDescription"),
    addOwners: () => translate("studio.rag.editor.ownership.addOwners"),
    added: ({ email }: { email: string }) =>
      translate("studio.rag.editor.ownership.added", { email }),
    addedMultiple: (count: number) =>
      translate("studio.rag.editor.ownership.addedMultiple", { count }),
    removed: ({ email }: { email: string }) =>
      translate("studio.rag.editor.ownership.removed", { email }),
    removedMultiple: (count: number) =>
      translate("studio.rag.editor.ownership.removedMultiple", { count }),
    cancel: () => translate("studio.rag.editor.ownership.cancel"),
    columns: {
      name: () => translate("studio.rag.editor.ownership.columnsName"),
      email: () => translate("studio.rag.editor.ownership.columnsEmail"),
    },
    dismissSuccess: () =>
      translate("studio.rag.editor.ownership.dismissSuccess"),
    lookupError: () => translate("studio.rag.editor.ownership.lookupError"),
    lookupLabel: () => translate("studio.rag.editor.ownership.lookupLabel"),
    noUsers: () => translate("studio.rag.editor.ownership.noUsers"),
    primary: () => translate("studio.rag.editor.ownership.primary"),
    remove: () => translate("studio.rag.editor.ownership.remove"),
    removeOwner: (name: string) =>
      translate("studio.rag.editor.ownership.removeOwner", { name }),
    retry: () => translate("studio.rag.editor.ownership.retry"),
    search: () => translate("studio.rag.editor.ownership.search"),
    searchPrompt: () => translate("studio.rag.editor.ownership.searchPrompt"),
    searching: () => translate("studio.rag.editor.ownership.searching"),
  },
  review: {
    dataDefinition: () => translate("studio.rag.editor.review.dataDefinition"),
    ownership: () => translate("studio.rag.editor.review.ownership"),
    sourceSystem: () => translate("studio.rag.editor.review.sourceSystem"),
    classificationGovernance: () =>
      translate("studio.rag.editor.review.classificationGovernance"),
    name: () => translate("studio.rag.editor.review.name"),
    description: () => translate("studio.rag.editor.review.description"),
    owners: () => translate("studio.rag.editor.review.owners"),
    sourceType: () => translate("studio.rag.editor.review.sourceType"),
    datasourceType: () => translate("studio.rag.editor.review.datasourceType"),
    sourceName: () => translate("studio.rag.editor.review.sourceName"),
    exclusionFilters: () =>
      translate("studio.rag.editor.review.exclusionFilters"),
    customTags: () => translate("studio.rag.editor.review.customTags"),
    classification: () => translate("studio.rag.editor.review.classification"),
    empty: () => translate("studio.rag.editor.review.empty"),
    nextStepsTitle: () => translate("studio.rag.editor.review.nextStepsTitle"),
    nextSteps: {
      intro: () => translate("studio.rag.editor.review.nextSteps.intro"),
      items: [
        "studio.rag.editor.review.nextSteps.indexing",
        "studio.rag.editor.review.nextSteps.ready",
      ].map((key) => () => translate(key)),
    },
  },
};
