import { translate } from "@/locales/translator";

const formatReviewerList = (reviewers: string[]) =>
  new Intl.ListFormat("en", {
    style: "long",
    type: "conjunction",
  }).format(reviewers);

export const expertAgentsTranslations = {
  actions: {
    cloneAccessError: () => translate("studio.expertAgents.clone.accessError"),
    cloneOpening: () => translate("studio.expertAgents.clone.opening"),
    cloneTitle: () => translate("studio.expertAgents.clone.confirmTitle"),
    cloneDescription: () =>
      translate("studio.expertAgents.clone.confirmDescription"),
    confirmClone: () => translate("studio.expertAgents.clone.confirmAction"),
    addOwners: () => translate("studio.expertAgents.actions.addOwners"),
    cancel: () => translate("studio.expertAgents.actions.cancel"),
    clone: () => translate("studio.expertAgents.actions.clone"),
    cloneMenu: () => translate("studio.expertAgents.actions.cloneMenu"),
    cloneSuccess: (name: string) =>
      translate("studio.expertAgents.actions.cloneSuccess", { name }),
    cloneError: () => translate("studio.expertAgents.actions.cloneError"),
    cloning: () => translate("studio.expertAgents.actions.cloning"),
    deactivate: () => translate("studio.expertAgents.actions.deactivate"),
    edit: () => translate("studio.expertAgents.actions.edit"),
    evalTesting: () => translate("studio.expertAgents.actions.evalTesting"),
    generate: () => translate("studio.expertAgents.actions.generate"),
    menuAriaLabel: () => translate("studio.expertAgents.actions.menuAriaLabel"),
    more: () => translate("studio.expertAgents.actions.more"),
    play: () => translate("studio.expertAgents.actions.play"),
    moveToStaging: () => translate("studio.expertAgents.actions.moveToStaging"),
    moveToStagingTitle: () =>
      translate("studio.expertAgents.moveToStaging.confirmTitle"),
    moveToStagingDescription: () =>
      translate("studio.expertAgents.moveToStaging.confirmDescription"),
    confirmMoveToStaging: () =>
      translate("studio.expertAgents.moveToStaging.confirmAction"),
    moveToStagingError: () =>
      translate("studio.expertAgents.moveToStaging.error"),
    checkingCollisions: () =>
      translate("studio.expertAgents.moveToStaging.checking"),
    checkingCollisionsDescription: () =>
      translate("studio.expertAgents.moveToStaging.checkingDescription"),
    movedToStaging: (name: string) =>
      translate("studio.expertAgents.moveToStaging.success", { name }),
    stagingCollisionTitle: () =>
      translate("studio.expertAgents.moveToStaging.collisionTitle"),
    stagingCollisionText: () =>
      translate("studio.expertAgents.moveToStaging.collisionText"),
    stagingCollisionContact: () =>
      translate("studio.expertAgents.moveToStaging.collisionContact"),
    moveToDraft: () => translate("studio.expertAgents.actions.moveToDraft"),
    moveToDraftTitle: () =>
      translate("studio.expertAgents.moveToDraft.confirmTitle"),
    moveToDraftDescription: () =>
      translate("studio.expertAgents.moveToDraft.confirmDescription"),
    confirmMoveToDraft: () =>
      translate("studio.expertAgents.moveToDraft.confirmAction"),
    moveToDraftError: () => translate("studio.expertAgents.moveToDraft.error"),
    submitForReviewError: () =>
      translate("studio.expertAgents.submitForReview.error"),
    submitForReview: () =>
      translate("studio.expertAgents.actions.submitForReview"),
    submitForReviewTitle: () =>
      translate("studio.expertAgents.submitForReview.confirmTitle"),
    submitForReviewDescription: () =>
      translate("studio.expertAgents.submitForReview.confirmDescription"),
    confirmSubmitForReview: () =>
      translate("studio.expertAgents.submitForReview.confirmAction"),
    submittedForReview: (name: string) =>
      translate("studio.expertAgents.submitForReview.success", { name }),
    submitCollisionTitle: () =>
      translate("studio.expertAgents.submitForReview.collisionTitle"),
    submitCollisionText: () =>
      translate("studio.expertAgents.submitForReview.collisionText"),
    submitCollisionContact: () =>
      translate("studio.expertAgents.submitForReview.collisionContact"),
    runUtteranceCollision: () =>
      translate("studio.expertAgents.submitForReview.runCollision"),
    stagingCloneConflictTitle: (name?: string) =>
      name
        ? translate(
            "studio.expertAgents.moveToStaging.cloneConflictNamedTitle",
            { name },
          )
        : translate("studio.expertAgents.moveToStaging.cloneConflictTitle"),
    stagingCloneConflictText: () =>
      translate("studio.expertAgents.moveToStaging.cloneConflictText"),
    submitCloneConflictTitle: (name?: string) =>
      name
        ? translate(
            "studio.expertAgents.submitForReview.cloneConflictNamedTitle",
            { name },
          )
        : translate("studio.expertAgents.submitForReview.cloneConflictTitle"),
    submitCloneConflictText: () =>
      translate("studio.expertAgents.submitForReview.cloneConflictText"),
    withdrawFromReview: () =>
      translate("studio.expertAgents.actions.withdrawFromReview"),
    deactivateTitle: () => translate("studio.expertAgents.deactivate.title"),
    deactivateDescription: () =>
      translate("studio.expertAgents.deactivate.description"),
    deactivateConfirm: () =>
      translate("studio.expertAgents.deactivate.confirm"),
    withdrawTitle: () => translate("studio.expertAgents.withdraw.title"),
    withdrawDescription: () =>
      translate("studio.expertAgents.withdraw.description"),
    withdrawConfirm: () => translate("studio.expertAgents.withdraw.confirm"),
  },
  accordions: {
    escalationRules: () =>
      translate("studio.expertAgents.accordions.escalationRules"),
    sampleUtterances: () =>
      translate("studio.expertAgents.accordions.sampleUtterances"),
    systemInstruction: () =>
      translate("studio.expertAgents.accordions.systemInstruction"),
  },
  columns: {
    category: () => translate("studio.expertAgents.columns.category"),
    description: () => translate("studio.expertAgents.columns.description"),
    lastEditTime: () => translate("studio.expertAgents.columns.lastEditTime"),
    name: () => translate("studio.expertAgents.columns.name"),
    owner: () => translate("studio.expertAgents.columns.owner"),
    status: () => translate("studio.expertAgents.columns.status"),
  },
  sortLabels: {
    category: () => translate("studio.expertAgents.sortLabels.category"),
    description: () => translate("studio.expertAgents.sortLabels.description"),
    lastEditTime: () =>
      translate("studio.expertAgents.sortLabels.lastEditTime"),
    name: () => translate("studio.expertAgents.sortLabels.name"),
    owner: () => translate("studio.expertAgents.sortLabels.owner"),
    status: () => translate("studio.expertAgents.sortLabels.status"),
  },
  common: {
    categoryPlaceholder: () =>
      translate("studio.expertAgents.common.categoryPlaceholder"),
    notAvailable: () => translate("studio.expertAgents.common.notAvailable"),
    none: () => translate("studio.expertAgents.common.none"),
    additionalCount: (count: number) =>
      translate("studio.expertAgents.common.additionalCount", { count }),
    showLess: () => translate("studio.expertAgents.common.showLess"),
    viewAll: () => translate("studio.expertAgents.common.viewAll"),
    uncategorized: () => translate("studio.expertAgents.common.uncategorized"),
    unknown: () => translate("studio.expertAgents.common.unknown"),
  },
  drawer: {
    draftNextSteps: () =>
      translate("studio.expertAgents.drawer.draftNextSteps"),
    fixCollisions: () => translate("studio.expertAgents.drawer.fixCollisions"),
    evaluateAgent: () => translate("studio.expertAgents.drawer.evaluateAgent"),
    failedMessage: () => translate("studio.expertAgents.drawer.failedMessage"),
    failedSlackChannel: () =>
      translate("studio.expertAgents.drawer.failedSlackChannel"),
    failedSlackChannelName: () =>
      translate("studio.expertAgents.drawer.failedSlackChannelName"),
    viewMore: () => translate("studio.expertAgents.drawer.viewMore"),
    dataSources: () => translate("studio.expertAgents.drawer.dataSources"),
    collectionLoading: () =>
      translate("studio.expertAgents.drawer.collectionLoading"),
    dataSourcesLoading: () =>
      translate("studio.expertAgents.drawer.dataSourcesLoading"),
    collectionError: () =>
      translate("studio.expertAgents.drawer.collectionError"),
    loading: () => translate("studio.expertAgents.drawer.loading"),
    unavailableTitle: () =>
      translate("studio.expertAgents.drawer.unavailableTitle"),
    unavailableText: () =>
      translate("studio.expertAgents.drawer.unavailableText"),
    loadError: () => translate("studio.expertAgents.drawer.loadError"),
    retry: () => translate("studio.expertAgents.drawer.retry"),
    created: () => translate("studio.expertAgents.drawer.created"),
    createdBy: () => translate("studio.expertAgents.drawer.createdBy"),
    description: () => translate("studio.expertAgents.drawer.description"),
    lastEdit: () => translate("studio.expertAgents.drawer.lastEdit"),
    lastEditBy: (date: string, user: string) =>
      translate("studio.expertAgents.drawer.lastEditBy", { date, user }),
    owners: () => translate("studio.expertAgents.drawer.owners"),
    ragCollection: () => translate("studio.expertAgents.drawer.ragCollection"),
    titleFallback: () => translate("studio.expertAgents.drawer.titleFallback"),
    tools: () => translate("studio.expertAgents.drawer.tools"),
  },
  escalation: {
    actionType: () => translate("studio.expertAgents.escalation.actionType"),
    cardOverline: () =>
      translate("studio.expertAgents.escalation.cardOverline"),
    injectedParams: () =>
      translate("studio.expertAgents.escalation.injectedParams"),
    noRules: () => translate("studio.expertAgents.escalation.noRules"),
    responseMessage: () =>
      translate("studio.expertAgents.escalation.responseMessage"),
    ruleName: () => translate("studio.expertAgents.escalation.ruleName"),
    toolId: () => translate("studio.expertAgents.escalation.toolId"),
    topics: () => translate("studio.expertAgents.escalation.topics"),
    triggerTopics: () =>
      translate("studio.expertAgents.escalation.triggerTopics"),
    viewAllTriggerTopics: (count: number) =>
      translate("studio.expertAgents.escalation.viewAllTriggerTopics", {
        count: String(count),
      }),
  },
  filters: {
    active: () => translate("studio.expertAgents.filters.active"),
    all: () => translate("studio.expertAgents.filters.all"),
    category: () => translate("studio.expertAgents.filters.category"),
    deactivated: () => translate("studio.expertAgents.filters.deactivated"),
    draft: () => translate("studio.expertAgents.filters.draft"),
    failed: () => translate("studio.expertAgents.filters.failed"),
    mine: () => translate("studio.expertAgents.filters.mine"),
    ownership: () => translate("studio.expertAgents.filters.ownership"),
    pending: () => translate("studio.expertAgents.filters.pending"),
    staging: () => translate("studio.expertAgents.filters.staging"),
    status: () => translate("studio.expertAgents.filters.status"),
  },
  page: {
    closeSavedBanner: () =>
      translate("studio.expertAgents.page.closeSavedBanner"),
    create: () => translate("studio.expertAgents.page.create"),
    description: () => translate("studio.expertAgents.page.description"),
    emptyDescription: () =>
      translate("studio.expertAgents.page.emptyDescription"),
    emptyTitle: () => translate("studio.expertAgents.page.emptyTitle"),
    errorDescription: () =>
      translate("studio.expertAgents.page.errorDescription"),
    errorTitle: () => translate("studio.expertAgents.page.errorTitle"),
    generate: () => translate("studio.expertAgents.actions.generate"),
    noResultsDescription: () =>
      translate("studio.expertAgents.page.noResultsDescription"),
    noResultsTitle: () => translate("studio.expertAgents.page.noResultsTitle"),
    searchLabel: () => translate("studio.expertAgents.page.searchLabel"),
    title: (count: number) =>
      translate("studio.expertAgents.page.title", { count: String(count) }),
    savedAsDraft: (name: string) =>
      translate("studio.expertAgents.page.savedAsDraft", { name }),
    savedAsDraftPrefix: () =>
      translate("studio.expertAgents.page.savedAsDraftPrefix"),
    savedAsDraftSuffix: () =>
      translate("studio.expertAgents.page.savedAsDraftSuffix"),
  },
  prompt: {
    errorText: () => translate("studio.expertAgents.prompt.errorText"),
    errorTitle: () => translate("studio.expertAgents.prompt.errorTitle"),
    loading: () => translate("studio.expertAgents.prompt.loading"),
  },
  reviewers: {
    accessError: () => translate("studio.expertAgents.reviewers.accessError"),
    actionsColumn: () =>
      translate("studio.expertAgents.reviewers.actionsColumn"),
    add: () => translate("studio.expertAgents.reviewers.add"),
    addTitle: () => translate("studio.expertAgents.reviewers.addTitle"),
    addedByColumn: () =>
      translate("studio.expertAgents.reviewers.addedByColumn"),
    addedSuccess: (reviewers: string[]) =>
      translate(
        reviewers.length === 1
          ? "studio.expertAgents.reviewers.addedSuccessSingle"
          : "studio.expertAgents.reviewers.addedSuccess",
        {
          reviewers: formatReviewerList(reviewers),
        },
      ),
    backToSkills: () => translate("studio.expertAgents.reviewers.backToSkills"),
    bulkApiError: () => translate("studio.expertAgents.reviewers.bulkApiError"),
    adding: () => translate("studio.expertAgents.reviewers.adding"),
    alreadyAdded: () => translate("studio.expertAgents.reviewers.alreadyAdded"),
    cancel: () => translate("studio.expertAgents.reviewers.cancel"),
    close: () => translate("studio.expertAgents.reviewers.close"),
    cannotRemoveSelf: () =>
      translate("studio.expertAgents.reviewers.cannotRemoveSelf"),
    cannotRemove: () => translate("studio.expertAgents.reviewers.cannotRemove"),
    checkingAccess: () =>
      translate("studio.expertAgents.reviewers.checkingAccess"),
    confirm: () => translate("studio.expertAgents.reviewers.confirm"),
    deleteSelected: () =>
      translate("studio.expertAgents.reviewers.deleteSelected"),
    emailColumn: () => translate("studio.expertAgents.reviewers.emailColumn"),
    emailLabel: () => translate("studio.expertAgents.reviewers.emailLabel"),
    emailPlaceholder: () =>
      translate("studio.expertAgents.reviewers.emailPlaceholder"),
    description: () => translate("studio.expertAgents.reviewers.description"),
    dismissFeedback: () =>
      translate("studio.expertAgents.reviewers.dismissFeedback"),
    empty: () => translate("studio.expertAgents.reviewers.empty"),
    emptyDescription: () =>
      translate("studio.expertAgents.reviewers.emptyDescription"),
    loadError: () => translate("studio.expertAgents.reviewers.loadError"),
    loading: () => translate("studio.expertAgents.reviewers.loading"),
    lookupError: () => translate("studio.expertAgents.reviewers.lookupError"),
    manage: () => translate("studio.expertAgents.reviewers.manage"),
    allReviewers: () => translate("studio.expertAgents.reviewers.allReviewers"),
    myReviewers: () => translate("studio.expertAgents.reviewers.myReviewers"),
    nameColumn: () => translate("studio.expertAgents.reviewers.nameColumn"),
    noUsers: () => translate("studio.expertAgents.reviewers.noUsers"),
    notEmployee: () => translate("studio.expertAgents.reviewers.notEmployee"),
    remove: () => translate("studio.expertAgents.reviewers.remove"),
    removing: () => translate("studio.expertAgents.reviewers.removing"),
    removeSelected: () =>
      translate("studio.expertAgents.reviewers.removeSelected"),
    removeAria: (email: string) =>
      translate("studio.expertAgents.reviewers.removeAria", { email }),
    removedSuccess: (reviewers: string[]) =>
      translate(
        reviewers.length === 1
          ? "studio.expertAgents.reviewers.removedSuccessSingle"
          : "studio.expertAgents.reviewers.removedSuccess",
        {
          reviewers: formatReviewerList(reviewers),
        },
      ),
    retry: () => translate("studio.expertAgents.reviewers.retry"),
    search: () => translate("studio.expertAgents.reviewers.search"),
    searchByEmail: () =>
      translate("studio.expertAgents.reviewers.searchByEmail"),
    searching: () => translate("studio.expertAgents.reviewers.searching"),
    searchPrompt: () => translate("studio.expertAgents.reviewers.searchPrompt"),
    saveError: () => translate("studio.expertAgents.reviewers.saveError"),
    saving: () => translate("studio.expertAgents.reviewers.saving"),
    title: () => translate("studio.expertAgents.reviewers.title"),
    tabsLabel: () => translate("studio.expertAgents.reviewers.tabsLabel"),
  },
  status: {
    active: () => translate("studio.expertAgents.status.active"),
    deactivated: () => translate("studio.expertAgents.status.deactivated"),
    draft: () => translate("studio.expertAgents.status.draft"),
    failed: () => translate("studio.expertAgents.status.failed"),
    pending: () => translate("studio.expertAgents.status.pending"),
    staging: () => translate("studio.expertAgents.status.staging"),
  },
} as const;
