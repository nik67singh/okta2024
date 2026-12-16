import { translate } from "@/locales/translator";

export const editExpertAgentNewTranslations = {
  actions: {
    add: () => translate("studio.expertAgents.editNew.actions.add"),
    cancel: () => translate("studio.expertAgents.editNew.actions.cancel"),
    checkCollisions: () =>
      translate("studio.expertAgents.editNew.actions.checkCollisions"),
    checking: () => translate("studio.expertAgents.editNew.actions.checking"),
    delete: () => translate("studio.expertAgents.editNew.actions.delete"),
    deleteSelectedUtterances: () =>
      translate("studio.expertAgents.editNew.actions.deleteSelectedUtterances"),
    downloadUtterancesCsv: () =>
      translate("studio.expertAgents.editNew.actions.downloadUtterancesCsv"),
    edit: () => translate("studio.expertAgents.editNew.actions.edit"),
    save: () => translate("studio.expertAgents.editNew.actions.save"),
    saveChanges: () =>
      translate("studio.expertAgents.editNew.actions.saveChanges"),
    saveAsDraft: () =>
      translate("studio.expertAgents.editNew.actions.saveAsDraft"),
    submitForStaging: () =>
      translate("studio.expertAgents.editNew.actions.submitForStaging"),
  },
  submitForStaging: {
    collision: () =>
      translate("studio.expertAgents.editNew.submitForStaging.collision"),
  },
  saveDraft: {
    success: (agentName: string) =>
      translate("studio.expertAgents.editNew.saveDraft.success", { agentName }),
    error: (message: string) =>
      translate("studio.expertAgents.editNew.saveDraft.error", { message }),
  },
  collision: {
    checkingStep: () =>
      translate("studio.expertAgents.editNew.collision.checkingStep"),
    checkingReview: () =>
      translate("studio.expertAgents.editNew.collision.checkingReview"),
    checkFailed: () =>
      translate("studio.expertAgents.editNew.collision.checkFailed"),
    ready: (agentName: string) =>
      translate("studio.expertAgents.editNew.collision.ready", { agentName }),
    viewDetails: () =>
      translate("studio.expertAgents.editNew.collision.viewDetails"),
    leaveTitle: () =>
      translate("studio.expertAgents.editNew.collision.leaveTitle"),
    leaveMessage: () =>
      translate("studio.expertAgents.editNew.collision.leaveMessage"),
    stay: () => translate("studio.expertAgents.editNew.collision.stay"),
    leave: () => translate("studio.expertAgents.editNew.collision.leave"),
    unchecked: () =>
      translate("studio.expertAgents.editNew.collision.unchecked"),
    noneFound: () =>
      translate("studio.expertAgents.editNew.collision.noneFound"),
    collapse: () => translate("studio.expertAgents.editNew.collision.collapse"),
    collapseUtterance: () =>
      translate("studio.expertAgents.editNew.collision.collapseUtterance"),
    expand: () => translate("studio.expertAgents.editNew.collision.expand"),
    expandUtterance: () =>
      translate("studio.expertAgents.editNew.collision.expandUtterance"),
    high: () => translate("studio.expertAgents.editNew.collision.high"),
    postCheckHighCollisionNotice: (count: number) =>
      translate(
        "studio.expertAgents.editNew.collision.postCheckHighCollisionNotice",
        { count },
      ),
    highCollisionNotice: (count: number) =>
      translate(
        count === 1
          ? "studio.expertAgents.editNew.collision.highCollisionNoticeSingle"
          : "studio.expertAgents.editNew.collision.highCollisionNotice",
        { count },
      ),
    info: () => translate("studio.expertAgents.editNew.collision.info"),
    medium: () => translate("studio.expertAgents.editNew.collision.medium"),
    noConflicts: () =>
      translate("studio.expertAgents.editNew.collision.noConflicts"),
    low: () => translate("studio.expertAgents.editNew.collision.low"),
    panelDescriptionHigh: (agentCount: number) =>
      translate(
        agentCount > 1
          ? "studio.expertAgents.editNew.collision.panelDescriptionHighMultiple"
          : "studio.expertAgents.editNew.collision.panelDescriptionHigh",
      ),
    panelDescriptionMedium: () =>
      translate("studio.expertAgents.editNew.collision.panelDescriptionMedium"),
    panelDescriptionLow: () =>
      translate("studio.expertAgents.editNew.collision.panelDescriptionLow"),
    panelTitle: (
      matchCount: number,
      severity: "high" | "medium" | "low" | "mixed",
    ) => {
      const values = { matchCount, plural: matchCount === 1 ? "" : "s" };
      switch (severity) {
        case "high":
          return translate(
            "studio.expertAgents.editNew.collision.panelTitle.high",
            values,
          );
        case "medium":
          return translate(
            "studio.expertAgents.editNew.collision.panelTitle.medium",
            values,
          );
        case "low":
          return translate(
            "studio.expertAgents.editNew.collision.panelTitle.low",
            values,
          );
        case "mixed":
          return translate(
            "studio.expertAgents.editNew.collision.panelTitle.mixed",
            values,
          );
      }
    },
  },
  deletion: {
    summary: (count: number) =>
      translate(
        count === 1
          ? "studio.expertAgents.editNew.deletion.summarySingle"
          : "studio.expertAgents.editNew.deletion.summaryMultiple",
        { count },
      ),
    title: (count: number) =>
      translate(
        count === 1
          ? "studio.expertAgents.editNew.deletion.titleSingle"
          : "studio.expertAgents.editNew.deletion.titleMultiple",
        { count },
      ),
    confirm: (count: number) =>
      translate(
        count === 1
          ? "studio.expertAgents.editNew.deletion.confirmSingle"
          : "studio.expertAgents.editNew.deletion.confirmMultiple",
        { count },
      ),
    success: (count: number) =>
      translate(
        count === 1
          ? "studio.expertAgents.editNew.deletion.successSingle"
          : "studio.expertAgents.editNew.deletion.successMultiple",
        { count },
      ),
    error: () => translate("studio.expertAgents.editNew.deletion.error"),
    partialFailure: (count: number) =>
      translate("studio.expertAgents.editNew.deletion.partialFailure", {
        count,
      }),
    dismiss: () => translate("studio.expertAgents.editNew.deletion.dismiss"),
  },
  editWarning: {
    title: () => translate("studio.expertAgents.editNew.editWarning.title"),
    description: () =>
      translate("studio.expertAgents.editNew.editWarning.description"),
    dontShowAgain: () =>
      translate("studio.expertAgents.editNew.editWarning.dontShowAgain"),
    confirm: () => translate("studio.expertAgents.editNew.editWarning.confirm"),
  },
  errors: {
    duplicateUtterances: (count: number) =>
      translate(
        count === 1
          ? "studio.expertAgents.createNew.errors.duplicateUtterance"
          : "studio.expertAgents.editNew.errors.duplicateUtterances",
        { count },
      ),
    utteranceRequired: () =>
      translate("studio.expertAgents.editNew.errors.utteranceRequired"),
    utteranceSave: () =>
      translate("studio.expertAgents.editNew.errors.utteranceSave"),
    load: () => translate("studio.expertAgents.editNew.errors.load"),
    loadTitle: () => translate("studio.expertAgents.editNew.errors.loadTitle"),
    notFound: () => translate("studio.expertAgents.editNew.errors.notFound"),
    permissionText: () =>
      translate("studio.expertAgents.editNew.errors.permissionText"),
    permissionTitle: () =>
      translate("studio.expertAgents.editNew.errors.permissionTitle"),
    deactivatedText: () =>
      translate("studio.expertAgents.editNew.errors.deactivatedText"),
    deactivatedTitle: () =>
      translate("studio.expertAgents.editNew.errors.deactivatedTitle"),
    statusText: () =>
      translate("studio.expertAgents.editNew.errors.statusText"),
    statusTitle: () =>
      translate("studio.expertAgents.editNew.errors.statusTitle"),
    save: () => translate("studio.expertAgents.editNew.errors.save"),
    toolChangesFailed: () =>
      translate("studio.expertAgents.editNew.errors.toolChangesFailed"),
    saveToast: () => translate("studio.expertAgents.editNew.errors.saveToast"),
    unknown: () => translate("studio.expertAgents.editNew.errors.unknown"),
    utterancesRequired: () =>
      translate("studio.expertAgents.editNew.errors.utterancesRequired"),
    incompleteDraft: () =>
      translate("studio.expertAgents.editNew.errors.incompleteDraft"),
  },
  fields: {
    severity: () => translate("studio.expertAgents.editNew.fields.severity"),
    createdBy: () => translate("studio.expertAgents.editNew.fields.createdBy"),
    status: () => translate("studio.expertAgents.editNew.fields.status"),
    utterance: () => translate("studio.expertAgents.editNew.fields.utterance"),
  },
  filters: {
    high: () => translate("studio.expertAgents.editNew.filters.high"),
    medium: () => translate("studio.expertAgents.editNew.filters.medium"),
    low: () => translate("studio.expertAgents.editNew.filters.low"),
    noneFound: () => translate("studio.expertAgents.editNew.filters.noneFound"),
    severity: () => translate("studio.expertAgents.editNew.filters.severity"),
  },
  loading: {
    deletingUtterances: () =>
      translate("studio.expertAgents.editNew.loading.deletingUtterances"),
    savingUtterance: () =>
      translate("studio.expertAgents.editNew.loading.savingUtterance"),
    checkingCollisions: () =>
      translate("studio.expertAgents.editNew.loading.checkingCollisions"),
    expertAgent: () =>
      translate("studio.expertAgents.editNew.loading.expertAgent"),
    saving: () => translate("studio.expertAgents.editNew.loading.saving"),
  },
  update: {
    success: () => translate("studio.expertAgents.editNew.update.success"),
    draftSuccess: () =>
      translate("studio.expertAgents.editNew.update.draftSuccess"),
  },
  review: {
    editDetails: () =>
      translate("studio.expertAgents.editNew.review.editDetails"),
    editMcpTools: () =>
      translate("studio.expertAgents.editNew.review.editMcpTools"),
    editDataCollections: () =>
      translate("studio.expertAgents.editNew.review.editDataCollections"),
    editOwnership: () =>
      translate("studio.expertAgents.editNew.review.editOwnership"),
    editUtterances: () =>
      translate("studio.expertAgents.editNew.review.editUtterances"),
    collisionDetails: () =>
      translate("studio.expertAgents.editNew.review.collisionDetails"),
    mediumCollisionNotice: () =>
      translate("studio.expertAgents.editNew.review.mediumCollisionNotice"),
    category: () => translate("studio.expertAgents.editNew.review.category"),
    collection: () =>
      translate("studio.expertAgents.editNew.review.collection"),
    dataCollections: () =>
      translate("studio.expertAgents.editNew.review.dataCollections"),
    description: () =>
      translate("studio.expertAgents.editNew.review.description"),
    details: () => translate("studio.expertAgents.editNew.review.details"),
    mcpTools: () => translate("studio.expertAgents.editNew.review.mcpTools"),
    name: () => translate("studio.expertAgents.editNew.review.name"),
    noTools: () => translate("studio.expertAgents.editNew.review.noTools"),
    ownership: () => translate("studio.expertAgents.editNew.review.ownership"),
    pendingCheck: () =>
      translate("studio.expertAgents.editNew.review.pendingCheck"),
    primaryOwner: () =>
      translate("studio.expertAgents.editNew.review.primaryOwner"),
    utteranceFilters: () =>
      translate("studio.expertAgents.editNew.review.utteranceFilters"),
    runCollisionChecks: () =>
      translate("studio.expertAgents.editNew.review.runCollisionChecks"),
    title: () => translate("studio.expertAgents.editNew.review.title"),
    systemInstruction: () =>
      translate("studio.expertAgents.editNew.review.systemInstruction"),
    tools: () => translate("studio.expertAgents.editNew.review.tools"),
  },
  table: {
    utterances: () => translate("studio.expertAgents.editNew.table.utterances"),
    lastModifiedOn: () =>
      translate("studio.expertAgents.editNew.table.lastModifiedOn"),
    actions: () => translate("studio.expertAgents.editNew.table.actions"),
    collision: () => translate("studio.expertAgents.editNew.table.collision"),
    collisionAgent: () =>
      translate("studio.expertAgents.editNew.table.collisionAgent"),
    collisionUtterance: () =>
      translate("studio.expertAgents.editNew.table.collisionUtterance"),
    empty: () => translate("studio.expertAgents.editNew.table.empty"),
    page: (page: number) =>
      translate("studio.expertAgents.editNew.table.page", { page }),
    rows: (count: number) =>
      translate("studio.expertAgents.editNew.table.rows", { count }),
    rowsRange: (start: number, end: number, total: number) =>
      translate("studio.expertAgents.editNew.table.rowsRange", {
        end,
        start,
        total,
      }),
    rowsPerPage: (count: number) =>
      translate("studio.expertAgents.editNew.table.rowsPerPage", { count }),
    searchUtterances: () =>
      translate("studio.expertAgents.editNew.table.searchUtterances"),
    selected: (count: number) =>
      translate("studio.expertAgents.editNew.table.selected", { count }),
    similarity: () => translate("studio.expertAgents.editNew.table.similarity"),
    owners: () => translate("studio.expertAgents.editNew.table.owners"),
  },
  utterances: {
    ariaEdit: (utterance: string) =>
      translate("studio.expertAgents.editNew.utterances.ariaEdit", {
        utterance,
      }),
    ariaSelect: (index: number) =>
      translate("studio.expertAgents.editNew.utterances.ariaSelect", {
        index,
      }),
    ariaSelectAll: () =>
      translate("studio.expertAgents.editNew.utterances.ariaSelectAll"),
    description: () =>
      translate("studio.expertAgents.editNew.utterances.description"),
    fileName: () =>
      translate("studio.expertAgents.editNew.utterances.fileName"),
    title: (count: number) =>
      translate("studio.expertAgents.editNew.utterances.title", { count }),
  },
  title: {
    description: () =>
      translate("studio.expertAgents.editNew.title.description"),
    heading: (name: string) =>
      translate("studio.expertAgents.editNew.title.heading", { name }),
  },
  toast: {
    saved: () => translate("studio.expertAgents.editNew.toast.saved"),
    toolChangesFailed: () =>
      translate("studio.expertAgents.editNew.toast.toolChangesFailed"),
  },
};
