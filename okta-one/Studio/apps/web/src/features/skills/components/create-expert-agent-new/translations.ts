import { translate } from "@/locales/translator";

export const createExpertAgentNewTranslations = {
  completion: {
    continueToEdit: () =>
      translate("studio.expertAgents.createNew.completion.continueToEdit"),
    description: () =>
      translate("studio.expertAgents.createNew.completion.description"),
    doItLater: () =>
      translate("studio.expertAgents.createNew.completion.doItLater"),
    saving: () => translate("studio.expertAgents.createNew.completion.saving"),
    nextStepsDescription: () =>
      translate(
        "studio.expertAgents.createNew.completion.nextStepsDescription",
      ),
    nextStepsTitle: () =>
      translate("studio.expertAgents.createNew.completion.nextStepsTitle"),
    runUtteranceCollision: () =>
      translate(
        "studio.expertAgents.createNew.completion.runUtteranceCollision",
      ),
    save: () => translate("studio.expertAgents.createNew.completion.save"),
    title: () => translate("studio.expertAgents.createNew.completion.title"),
  },
  actions: {
    add: () => translate("studio.expertAgents.createNew.actions.add"),
    cancelEdit: () =>
      translate("studio.expertAgents.createNew.actions.cancelEdit"),
    dismissNotice: () =>
      translate("studio.expertAgents.createNew.actions.dismissNotice"),
    deleteSelectedUtterances: () =>
      translate(
        "studio.expertAgents.createNew.actions.deleteSelectedUtterances",
      ),
    deletedUtterances: (count: number) =>
      translate("studio.expertAgents.createNew.actions.deletedUtterances", {
        count: String(count),
      }),
    dismissDeletionSuccess: () =>
      translate("studio.expertAgents.createNew.actions.dismissDeletionSuccess"),
    edit: () => translate("studio.expertAgents.createNew.actions.edit"),
    editUtterance: (utterance: string) =>
      translate("studio.expertAgents.createNew.actions.editUtterance", {
        utterance,
      }),
    generateWithAi: () =>
      translate("studio.expertAgents.createNew.actions.generateWithAi"),
    generating: () =>
      translate("studio.expertAgents.createNew.actions.generating"),
    remove: () => translate("studio.expertAgents.createNew.actions.remove"),
    removeUtterance: (utterance: string) =>
      translate("studio.expertAgents.createNew.actions.removeUtterance", {
        utterance,
      }),
    saveEdit: () => translate("studio.expertAgents.createNew.actions.saveEdit"),
  },
  empty: {
    utterancesDescription: () =>
      translate("studio.expertAgents.createNew.empty.utterancesDescription"),
    utterancesTitle: () =>
      translate("studio.expertAgents.createNew.empty.utterancesTitle"),
  },
  errors: {
    utteranceLimit: (limit: number) =>
      translate("studio.expertAgents.createNew.errors.utteranceLimit", {
        limit,
      }),
    duplicateUtterance: () =>
      translate("studio.expertAgents.createNew.errors.duplicateUtterance"),
    utteranceLimitExceededTitle: () =>
      translate(
        "studio.expertAgents.createNew.errors.utteranceLimitExceededTitle",
      ),
    utteranceLimitExceeded: (params: {
      adding: number;
      current: number;
      limit: number;
    }) =>
      translate("studio.expertAgents.createNew.errors.utteranceLimitExceeded", {
        adding: String(params.adding),
        current: String(params.current),
        limit: String(params.limit),
      }),
    noUtterancesGenerated: () =>
      translate("studio.expertAgents.createNew.errors.noUtterancesGenerated"),
    utteranceGeneration: () =>
      translate("studio.expertAgents.createNew.errors.utteranceGeneration"),
    utteranceGenerationTitle: () =>
      translate(
        "studio.expertAgents.createNew.errors.utteranceGenerationTitle",
      ),
    permissionText: () =>
      translate("studio.expertAgents.createNew.errors.permissionText"),
    permissionTitle: () =>
      translate("studio.expertAgents.createNew.errors.permissionTitle"),
  },
  mcpTools: {
    columns: {
      serverName: () =>
        translate("studio.expertAgents.createNew.mcpTools.columns.serverName"),
      status: () =>
        translate("studio.expertAgents.createNew.mcpTools.columns.status"),
      toolName: () =>
        translate("studio.expertAgents.createNew.mcpTools.columns.toolName"),
    },
    description: () =>
      translate("studio.expertAgents.createNew.mcpTools.description"),
    empty: () => translate("studio.expertAgents.createNew.mcpTools.empty"),
    error: () => translate("studio.expertAgents.createNew.mcpTools.error"),
    search: () => translate("studio.expertAgents.createNew.mcpTools.search"),
    title: () => translate("studio.expertAgents.createNew.mcpTools.title"),
  },
  dataCollections: {
    columns: {
      collection: () =>
        translate(
          "studio.expertAgents.createNew.dataCollections.columns.collection",
        ),
      dataSources: () =>
        translate(
          "studio.expertAgents.createNew.dataCollections.columns.dataSources",
        ),
      description: () =>
        translate(
          "studio.expertAgents.createNew.dataCollections.columns.description",
        ),
      owner: () =>
        translate(
          "studio.expertAgents.createNew.dataCollections.columns.owner",
        ),
      status: () =>
        translate(
          "studio.expertAgents.createNew.dataCollections.columns.status",
        ),
    },
    description: () =>
      translate("studio.expertAgents.createNew.dataCollections.description"),
    info: () => translate("studio.expertAgents.createNew.dataCollections.info"),
    empty: () =>
      translate("studio.expertAgents.createNew.dataCollections.empty"),
    error: () =>
      translate("studio.expertAgents.createNew.dataCollections.error"),
    title: () =>
      translate("studio.expertAgents.createNew.dataCollections.title"),
  },
  ownership: {
    lookupLabel: () =>
      translate("studio.expertAgents.createNew.ownership.lookupLabel"),
    searchPrompt: () =>
      translate("studio.expertAgents.createNew.ownership.searchPrompt"),
    searching: () =>
      translate("studio.expertAgents.createNew.ownership.searching"),
    noUsers: () => translate("studio.expertAgents.createNew.ownership.noUsers"),
    lookupError: () =>
      translate("studio.expertAgents.createNew.ownership.lookupError"),
    retry: () => translate("studio.expertAgents.createNew.ownership.retry"),
    addedMultiple: (count: number) =>
      translate("studio.expertAgents.createNew.ownership.addedMultiple", {
        count: String(count),
      }),
    removed: ({ email, name }: { email: string; name: string }) =>
      translate("studio.expertAgents.createNew.ownership.removed", {
        email,
        name,
      }),
    removedMultiple: (count: number) =>
      translate("studio.expertAgents.createNew.ownership.removedMultiple", {
        count: String(count),
      }),
    add: () => translate("studio.expertAgents.createNew.ownership.add"),
    addDescription: () =>
      translate("studio.expertAgents.createNew.ownership.addDescription"),
    added: ({ email, name }: { email: string; name: string }) =>
      translate("studio.expertAgents.createNew.ownership.added", {
        email,
        name,
      }),
    addOwners: () =>
      translate("studio.expertAgents.createNew.ownership.addOwners"),
    addTitle: () =>
      translate("studio.expertAgents.createNew.ownership.addTitle"),
    cancel: () => translate("studio.expertAgents.createNew.ownership.cancel"),
    columns: {
      email: () =>
        translate("studio.expertAgents.createNew.ownership.columns.email"),
      name: () =>
        translate("studio.expertAgents.createNew.ownership.columns.name"),
    },
    description: () =>
      translate("studio.expertAgents.createNew.ownership.description"),
    dismissSuccess: () =>
      translate("studio.expertAgents.createNew.ownership.dismissSuccess"),
    duplicateEmail: () =>
      translate("studio.expertAgents.createNew.ownership.duplicateEmail"),
    emailLabel: () =>
      translate("studio.expertAgents.createNew.ownership.emailLabel"),
    emailPlaceholder: () =>
      translate("studio.expertAgents.createNew.ownership.emailPlaceholder"),
    invalidEmail: () =>
      translate("studio.expertAgents.createNew.ownership.invalidEmail"),
    ownersDescription: () =>
      translate("studio.expertAgents.createNew.ownership.ownersDescription"),
    ownersTitle: (count: number) =>
      translate("studio.expertAgents.createNew.ownership.ownersTitle", {
        count: String(count),
      }),
    primary: () => translate("studio.expertAgents.createNew.ownership.primary"),
    remove: () => translate("studio.expertAgents.createNew.ownership.remove"),
    removeOwner: (name: string) =>
      translate("studio.expertAgents.createNew.ownership.removeOwner", {
        name,
      }),
    search: () => translate("studio.expertAgents.createNew.ownership.search"),
    title: () => translate("studio.expertAgents.createNew.ownership.title"),
  },
  fields: {
    addUtterances: () =>
      translate("studio.expertAgents.createNew.fields.addUtterances"),
    category: () => translate("studio.expertAgents.createNew.fields.category"),
    description: () =>
      translate("studio.expertAgents.createNew.fields.description"),
    expertAgentName: () =>
      translate("studio.expertAgents.createNew.fields.expertAgentName"),
    systemInstruction: () =>
      translate("studio.expertAgents.createNew.fields.systemInstruction"),
  },
  hints: {
    description: () =>
      translate("studio.expertAgents.createNew.hints.description"),
    descriptionGuidance: () =>
      translate("studio.expertAgents.createNew.hints.descriptionGuidance"),
    minimumUtterances: () =>
      translate("studio.expertAgents.createNew.hints.minimumUtterances"),
    systemInstruction: () =>
      translate("studio.expertAgents.createNew.hints.systemInstruction"),
    utteranceGuidance: () =>
      translate("studio.expertAgents.createNew.hints.utteranceGuidance"),
    utteranceInfo: () =>
      translate("studio.expertAgents.createNew.hints.utteranceInfo"),
    utterances: () =>
      translate("studio.expertAgents.createNew.hints.utterances"),
  },
  options: {
    selectCategory: () =>
      translate("studio.expertAgents.createNew.options.selectCategory"),
  },
  placeholders: {
    description: () =>
      translate("studio.expertAgents.createNew.placeholders.description"),
    expertAgentName: () =>
      translate("studio.expertAgents.createNew.placeholders.expertAgentName"),
    stepContent: () =>
      translate("studio.expertAgents.createNew.placeholders.stepContent"),
    systemInstruction: () =>
      translate("studio.expertAgents.createNew.placeholders.systemInstruction"),
    utterances: () =>
      translate("studio.expertAgents.createNew.placeholders.utterances"),
  },
  profile: {
    checkingName: () =>
      translate("studio.expertAgents.createNew.profile.checkingName"),
    description: () =>
      translate("studio.expertAgents.createNew.profile.description"),
    systemInstructionHeading: () =>
      translate(
        "studio.expertAgents.createNew.profile.systemInstructionHeading",
      ),
    title: () => translate("studio.expertAgents.createNew.profile.title"),
  },
  steps: {
    dataCollections: () =>
      translate("studio.expertAgents.createNew.steps.dataCollections"),
    dataCollectionsDescription: () =>
      translate(
        "studio.expertAgents.createNew.steps.dataCollectionsDescription",
      ),
    mcpTools: () => translate("studio.expertAgents.createNew.steps.mcpTools"),
    mcpToolsDescription: () =>
      translate("studio.expertAgents.createNew.steps.mcpToolsDescription"),
    ownership: () => translate("studio.expertAgents.createNew.steps.ownership"),
    ownershipDescription: () =>
      translate("studio.expertAgents.createNew.steps.ownershipDescription"),
    profile: () => translate("studio.expertAgents.createNew.steps.profile"),
    profileDescription: () =>
      translate("studio.expertAgents.createNew.steps.profileDescription"),
    utterances: () =>
      translate("studio.expertAgents.createNew.steps.utterances"),
    utterancesDescription: () =>
      translate("studio.expertAgents.createNew.steps.utterancesDescription"),
  },
  title: {
    backLink: () => translate("studio.expertAgents.createNew.title.backLink"),
    description: () =>
      translate("studio.expertAgents.createNew.title.description"),
    heading: () => translate("studio.expertAgents.createNew.title.heading"),
  },
  table: {
    search: () => translate("studio.expertAgents.createNew.table.search"),
    utterance: () => translate("studio.expertAgents.createNew.table.utterance"),
  },
  utterances: {
    count: (count: number) =>
      translate("studio.expertAgents.createNew.utterances.count", {
        count: String(count),
      }),
    minimum: (count: number) =>
      translate("studio.expertAgents.createNew.utterances.minimum", {
        count: String(count),
      }),
  },
  validation: {
    expertAgentNameExists: () =>
      translate(
        "studio.expertAgents.createNew.validation.expertAgentNameExists",
      ),
    expertAgentNameCheckFailed: () =>
      translate(
        "studio.expertAgents.createNew.validation.expertAgentNameCheckFailed",
      ),
    expertAgentNameTooLong: () =>
      translate(
        "studio.expertAgents.createNew.validation.expertAgentNameTooLong",
      ),
    category: () =>
      translate("studio.expertAgents.createNew.validation.category"),
    description: () =>
      translate("studio.expertAgents.createNew.validation.description"),
    expertAgentName: () =>
      translate("studio.expertAgents.createNew.validation.expertAgentName"),
    profile: () =>
      translate("studio.expertAgents.createNew.validation.profile"),
    systemInstruction: () =>
      translate("studio.expertAgents.createNew.validation.systemInstruction"),
    utterances: () =>
      translate("studio.expertAgents.createNew.validation.utterances"),
  },
} as const;
