import { translate } from "@/locales/translator";

export const adminTranslations = {
  nav: () => translate("studio.admin.nav"),
  page: {
    description: () => translate("studio.admin.page.description"),
    loading: () => translate("studio.admin.page.loading"),
    title: () => translate("studio.admin.page.title"),
  },
  denied: {
    text: () => translate("studio.admin.denied.text"),
    title: () => translate("studio.admin.denied.title"),
  },
  tabs: {
    ariaLabel: () => translate("studio.admin.tabs.ariaLabel"),
    auditLog: () => translate("studio.admin.tabs.auditLog"),
    lifecycle: () => translate("studio.admin.tabs.lifecycle"),
    owners: () => translate("studio.admin.tabs.owners"),
    superAdmins: () => translate("studio.admin.tabs.superAdmins"),
  },
  common: {
    actionsAriaLabel: (name: string) =>
      translate("studio.admin.common.actionsAriaLabel", { name }),
    cancel: () => translate("studio.admin.common.cancel"),
    confirm: () => translate("studio.admin.common.confirm"),
    error: () => translate("studio.admin.common.error"),
    loadError: () => translate("studio.admin.common.loadError"),
    notAvailable: () => translate("studio.admin.common.notAvailable"),
    retry: () => translate("studio.admin.common.retry"),
    working: () => translate("studio.admin.common.working"),
    you: () => translate("studio.admin.common.you"),
  },
  lifecycle: {
    actions: {
      deactivate: () => translate("studio.admin.lifecycle.actions.deactivate"),
      manageOwners: () =>
        translate("studio.admin.lifecycle.actions.manageOwners"),
      makeActive: () => translate("studio.admin.lifecycle.actions.makeActive"),
      makeDraft: () => translate("studio.admin.lifecycle.actions.makeDraft"),
      markFailed: () => translate("studio.admin.lifecycle.actions.markFailed"),
      moveToStaging: () =>
        translate("studio.admin.lifecycle.actions.moveToStaging"),
      submitForReview: () =>
        translate("studio.admin.lifecycle.actions.submitForReview"),
      reactivate: () => translate("studio.admin.lifecycle.actions.reactivate"),
    },
    columns: {
      name: () => translate("studio.admin.lifecycle.columns.name"),
      owners: () => translate("studio.admin.lifecycle.columns.owners"),
      source: () => translate("studio.admin.lifecycle.columns.source"),
      status: () => translate("studio.admin.lifecycle.columns.status"),
      updatedAt: () => translate("studio.admin.lifecycle.columns.updatedAt"),
    },
    deactivate: {
      body: () => translate("studio.admin.lifecycle.deactivate.body"),
      title: (name: string) =>
        translate("studio.admin.lifecycle.deactivate.title", { name }),
    },
    emptyDescription: () =>
      translate("studio.admin.lifecycle.emptyDescription"),
    emptyTitle: () => translate("studio.admin.lifecycle.emptyTitle"),
    filters: {
      status: () => translate("studio.admin.lifecycle.filters.status"),
    },
    noResultsDescription: () =>
      translate("studio.admin.lifecycle.noResultsDescription"),
    noResultsTitle: () => translate("studio.admin.lifecycle.noResultsTitle"),
    makeActive: {
      body: (name: string) =>
        translate("studio.admin.lifecycle.makeActive.body", { name }),
      bodyReplace: (name: string, original: string) =>
        translate("studio.admin.lifecycle.makeActive.bodyReplace", {
          name,
          original,
        }),
      title: (name: string) =>
        translate("studio.admin.lifecycle.makeActive.title", { name }),
    },
    makeDraft: {
      body: (name: string) =>
        translate("studio.admin.lifecycle.makeDraft.body", { name }),
      title: (name: string) =>
        translate("studio.admin.lifecycle.makeDraft.title", { name }),
    },
    markFailed: {
      body: (name: string) =>
        translate("studio.admin.lifecycle.markFailed.body", { name }),
      title: (name: string) =>
        translate("studio.admin.lifecycle.markFailed.title", { name }),
    },
    moveToStaging: {
      body: (name: string) =>
        translate("studio.admin.lifecycle.moveToStaging.body", { name }),
      title: (name: string) =>
        translate("studio.admin.lifecycle.moveToStaging.title", { name }),
    },
    submitForReview: {
      body: (name: string) =>
        translate("studio.admin.lifecycle.submitForReview.body", { name }),
      title: (name: string) =>
        translate("studio.admin.lifecycle.submitForReview.title", { name }),
    },
    reactivate: {
      body: () => translate("studio.admin.lifecycle.reactivate.body"),
      title: (name: string) =>
        translate("studio.admin.lifecycle.reactivate.title", { name }),
    },
    searchLabel: () => translate("studio.admin.lifecycle.searchLabel"),
    success: {
      deactivated: (name: string) =>
        translate("studio.admin.lifecycle.success.deactivated", { name }),
      deactivatedRenamed: (name: string, renamed: string) =>
        translate("studio.admin.lifecycle.success.deactivatedRenamed", {
          name,
          renamed,
        }),
      madeActive: (name: string) =>
        translate("studio.admin.lifecycle.success.madeActive", { name }),
      madeActiveReplacing: (name: string, replaced: string) =>
        translate("studio.admin.lifecycle.success.madeActiveReplacing", {
          name,
          replaced,
        }),
      madeDraft: (name: string) =>
        translate("studio.admin.lifecycle.success.madeDraft", { name }),
      markedFailed: (name: string) =>
        translate("studio.admin.lifecycle.success.markedFailed", { name }),
      movedToStaging: (name: string) =>
        translate("studio.admin.lifecycle.success.movedToStaging", { name }),
      submittedForReview: (name: string) =>
        translate("studio.admin.lifecycle.success.submittedForReview", {
          name,
        }),
      reactivated: (name: string) =>
        translate("studio.admin.lifecycle.success.reactivated", { name }),
    },
  },
  superAdmins: {
    alreadyAdmin: (email: string) =>
      translate("studio.admin.superAdmins.alreadyAdmin", { email }),
    columns: {
      email: () => translate("studio.admin.superAdmins.columns.email"),
      grantedAt: () => translate("studio.admin.superAdmins.columns.grantedAt"),
      grantedBy: () => translate("studio.admin.superAdmins.columns.grantedBy"),
      name: () => translate("studio.admin.superAdmins.columns.name"),
    },
    emailLabel: () => translate("studio.admin.superAdmins.emailLabel"),
    emptyDescription: () =>
      translate("studio.admin.superAdmins.emptyDescription"),
    emptyTitle: () => translate("studio.admin.superAdmins.emptyTitle"),
    grant: () => translate("studio.admin.superAdmins.grant"),
    granted: (email: string) =>
      translate("studio.admin.superAdmins.granted", { email }),
    invalidEmail: () => translate("studio.admin.superAdmins.invalidEmail"),
    revoke: () => translate("studio.admin.superAdmins.revoke"),
    revokeBody: () => translate("studio.admin.superAdmins.revokeBody"),
    revokeTitle: (name: string) =>
      translate("studio.admin.superAdmins.revokeTitle", { name }),
    revoked: (name: string) =>
      translate("studio.admin.superAdmins.revoked", { name }),
    title: () => translate("studio.admin.superAdmins.title"),
  },
  owners: {
    add: () => translate("studio.admin.owners.add"),
    added: (email: string) => translate("studio.admin.owners.added", { email }),
    agentLabel: () => translate("studio.admin.owners.agentLabel"),
    agentPlaceholder: () => translate("studio.admin.owners.agentPlaceholder"),
    alreadyOwner: (email: string) =>
      translate("studio.admin.owners.alreadyOwner", { email }),
    chooseAgent: () => translate("studio.admin.owners.chooseAgent"),
    columns: {
      email: () => translate("studio.admin.owners.columns.email"),
      name: () => translate("studio.admin.owners.columns.name"),
      status: () => translate("studio.admin.owners.columns.status"),
    },
    emailLabel: () => translate("studio.admin.owners.emailLabel"),
    emptyDescription: () => translate("studio.admin.owners.emptyDescription"),
    emptyTitle: () => translate("studio.admin.owners.emptyTitle"),
    readOnly: () => translate("studio.admin.owners.readOnly"),
    remove: () => translate("studio.admin.owners.remove"),
    removeBody: () => translate("studio.admin.owners.removeBody"),
    removeTitle: (name: string) =>
      translate("studio.admin.owners.removeTitle", { name }),
    removed: (name: string) =>
      translate("studio.admin.owners.removed", { name }),
  },
  auditLog: {
    actions: {
      activate: () => translate("studio.admin.auditLog.actions.activate"),
      clone: () => translate("studio.admin.auditLog.actions.clone"),
      create: () => translate("studio.admin.auditLog.actions.create"),
      deactivate: () => translate("studio.admin.auditLog.actions.deactivate"),
      delete: () => translate("studio.admin.auditLog.actions.delete"),
      makeDraft: () => translate("studio.admin.auditLog.actions.makeDraft"),
      markFailed: () => translate("studio.admin.auditLog.actions.markFailed"),
      ownerGrant: () => translate("studio.admin.auditLog.actions.ownerGrant"),
      ownerRevoke: () => translate("studio.admin.auditLog.actions.ownerRevoke"),
      reactivate: () => translate("studio.admin.auditLog.actions.reactivate"),
      smeGrant: () => translate("studio.admin.auditLog.actions.smeGrant"),
      smeRevoke: () => translate("studio.admin.auditLog.actions.smeRevoke"),
      toolAdd: () => translate("studio.admin.auditLog.actions.toolAdd"),
      toolRemove: () => translate("studio.admin.auditLog.actions.toolRemove"),
      update: () => translate("studio.admin.auditLog.actions.update"),
      utteranceBulkDelete: () =>
        translate("studio.admin.auditLog.actions.utteranceBulkDelete"),
      utteranceDelete: () =>
        translate("studio.admin.auditLog.actions.utteranceDelete"),
      utteranceEdit: () =>
        translate("studio.admin.auditLog.actions.utteranceEdit"),
    },
    changes: {
      addedRemoved: (field: string, added: string, removed: string) =>
        translate("studio.admin.auditLog.changes.addedRemoved", {
          added,
          field,
          removed,
        }),
      changed: (field: string) =>
        translate("studio.admin.auditLog.changes.changed", { field }),
      fromTo: (field: string, from: string, to: string) =>
        translate("studio.admin.auditLog.changes.fromTo", { field, from, to }),
      none: () => translate("studio.admin.auditLog.changes.none"),
      value: (field: string, value: string) =>
        translate("studio.admin.auditLog.changes.value", { field, value }),
    },
    columns: {
      action: () => translate("studio.admin.auditLog.columns.action"),
      agent: () => translate("studio.admin.auditLog.columns.agent"),
      changedAt: () => translate("studio.admin.auditLog.columns.changedAt"),
      changedBy: () => translate("studio.admin.auditLog.columns.changedBy"),
      changes: () => translate("studio.admin.auditLog.columns.changes"),
    },
    emptyDescription: () => translate("studio.admin.auditLog.emptyDescription"),
    emptyTitle: () => translate("studio.admin.auditLog.emptyTitle"),
    filters: {
      action: () => translate("studio.admin.auditLog.filters.action"),
      agent: () => translate("studio.admin.auditLog.filters.agent"),
      all: () => translate("studio.admin.auditLog.filters.all"),
      apply: () => translate("studio.admin.auditLog.filters.apply"),
      changedBy: () => translate("studio.admin.auditLog.filters.changedBy"),
      clear: () => translate("studio.admin.auditLog.filters.clear"),
      fromDate: () => translate("studio.admin.auditLog.filters.fromDate"),
      invalidDateOrder: () =>
        translate("studio.admin.auditLog.filters.invalidDateOrder"),
      toDate: () => translate("studio.admin.auditLog.filters.toDate"),
    },
    loadMore: () => translate("studio.admin.auditLog.loadMore"),
    title: () => translate("studio.admin.auditLog.title"),
  },
  errors: {
    byCode: (code: string) => translate(`studio.admin.errors.${code}`),
  },
} as const;
