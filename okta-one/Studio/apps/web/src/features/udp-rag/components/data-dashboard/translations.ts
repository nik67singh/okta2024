import { translate } from "@/locales/translator";

export const ragDashboardTranslations = {
  actions: {
    addDataSource: () => translate("studio.rag.actions.addDataSource"),
    approve: () => translate("studio.rag.actions.approve"),
    createCollection: () => translate("studio.rag.actions.createCollection"),
    edit: () => translate("studio.rag.actions.edit"),
    menuAriaLabel: (name: string) =>
      translate("studio.rag.actions.menuAriaLabel", { name }),
    reject: () => translate("studio.rag.actions.reject"),
    viewDataSource: () => translate("studio.rag.actions.viewDataSource"),
  },
  columns: {
    agents: () => translate("studio.rag.columns.agents"),
    collection: () => translate("studio.rag.columns.collection"),
    collections: () => translate("studio.rag.columns.collections"),
    contentLink: (count: number) =>
      translate("studio.rag.columns.contentLink", { count }),
    contentStatus: () => translate("studio.rag.columns.contentStatus"),
    dataSourceCount: () => translate("studio.rag.columns.dataSourceCount"),
    dataSources: () => translate("studio.rag.columns.dataSources"),
    description: () => translate("studio.rag.columns.description"),
    documents: () => translate("studio.rag.columns.documents"),
    name: () => translate("studio.rag.columns.name"),
    owner: () => translate("studio.rag.columns.owner"),
    owners: () => translate("studio.rag.columns.owners"),
    sourceType: () => translate("studio.rag.columns.sourceType"),
    status: () => translate("studio.rag.columns.status"),
    lastSyncTime: () => translate("studio.rag.columns.lastSyncTime"),
    source: () => translate("studio.rag.columns.source"),
    updatedAt: () => translate("studio.rag.columns.updatedAt"),
  },
  common: {
    emptyDescription: () => translate("studio.rag.common.emptyDescription"),
    lastSyncNotAvailable: () =>
      translate("studio.rag.common.lastSyncNotAvailable"),
    mine: () => translate("studio.rag.common.mine"),
    myCollections: () => translate("studio.rag.common.myCollections"),
    myDataSources: () => translate("studio.rag.common.myDataSources"),
    notAvailable: () => translate("studio.rag.common.notAvailable"),
    unknown: () => translate("studio.rag.common.unknown"),
  },
  dialog: {
    rejectCancel: () => translate("studio.rag.dialog.rejectCancel"),
    rejectDescription: () => translate("studio.rag.dialog.rejectDescription"),
    rejectReasonLabel: () => translate("studio.rag.dialog.rejectReasonLabel"),
    rejectReasonPlaceholder: () =>
      translate("studio.rag.dialog.rejectReasonPlaceholder"),
    rejectSubmit: () => translate("studio.rag.dialog.rejectSubmit"),
    rejectTitle: () => translate("studio.rag.dialog.rejectTitle"),
  },
  drawer: {
    approvedBy: () => translate("studio.rag.drawer.approvedBy"),
    cancel: () => translate("studio.rag.drawer.cancel"),
    chunking: () => translate("studio.rag.drawer.chunking"),
    classification: () => translate("studio.rag.drawer.classification"),
    collection: () => translate("studio.rag.drawer.collection"),
    collectionTitleFallback: () =>
      translate("studio.rag.drawer.collectionTitleFallback"),
    connectorValues: () => translate("studio.rag.drawer.connectorValues"),
    createdAt: () => translate("studio.rag.drawer.createdAt"),
    createdBy: () => translate("studio.rag.drawer.createdBy"),
    dataSources: () => translate("studio.rag.drawer.dataSources"),
    dataSourcesWithCount: (count: number) =>
      translate("studio.rag.drawer.dataSourcesWithCount", { count }),
    description: () => translate("studio.rag.drawer.description"),
    editCollection: () => translate("studio.rag.drawer.editCollection"),
    editDataSource: () => translate("studio.rag.drawer.editDataSource"),
    exclusionFilters: () => translate("studio.rag.drawer.exclusionFilters"),
    lastUpdated: () => translate("studio.rag.drawer.lastUpdated"),
    owner: () => translate("studio.rag.drawer.owner"),
    owners: () => translate("studio.rag.drawer.owners"),
    piiHandling: () => translate("studio.rag.drawer.piiHandling"),
    sourceType: () => translate("studio.rag.drawer.sourceType"),
    status: () => translate("studio.rag.drawer.status"),
    tags: () => translate("studio.rag.drawer.tags"),
    titleFallback: () => translate("studio.rag.drawer.titleFallback"),
    updatedBy: () => translate("studio.rag.drawer.updatedBy"),
  },
  filters: {
    ownership: () => translate("studio.rag.filters.ownership"),
    source: () => translate("studio.rag.filters.source"),
    status: () => translate("studio.rag.filters.status"),
  },
  savedNotice: {
    collectionMessage: (name: string) =>
      translate("studio.rag.dashboard.createdCollection", { name }),
    close: () => translate("studio.rag.dashboard.closeSavedNotice"),
    closeCollection: () =>
      translate("studio.rag.dashboard.closeSavedCollectionNotice"),
    // Split around the data source name so the name can render as a link.
    prefix: () => translate("studio.rag.dashboard.savedDataSourcePrefix"),
    suffix: () => translate("studio.rag.dashboard.savedDataSourceSuffix"),
  },
  page: {
    description: () => translate("studio.rag.page.description"),
    emptyCollectionsDescription: () =>
      translate("studio.rag.page.emptyCollectionsDescription"),
    emptyCollectionsTitle: () =>
      translate("studio.rag.page.emptyCollectionsTitle"),
    emptyDataSourcesDescription: () =>
      translate("studio.rag.page.emptyDataSourcesDescription"),
    emptyDataSourcesTitle: () =>
      translate("studio.rag.page.emptyDataSourcesTitle"),
    errorDescription: () => translate("studio.rag.page.errorDescription"),
    errorTitle: () => translate("studio.rag.page.errorTitle"),
    noResultsDescription: () =>
      translate("studio.rag.page.noResultsDescription"),
    noResultsTitle: () => translate("studio.rag.page.noResultsTitle"),
    searchCollections: () => translate("studio.rag.page.searchCollections"),
    searchDataSources: () => translate("studio.rag.page.searchDataSources"),
    title: () => translate("studio.rag.page.title"),
  },
  sortLabels: {
    collections: () => translate("studio.rag.sortLabels.collections"),
    dataSourceCount: () => translate("studio.rag.sortLabels.dataSourceCount"),
    dataSources: () => translate("studio.rag.sortLabels.dataSources"),
    description: () => translate("studio.rag.sortLabels.description"),
    owners: () => translate("studio.rag.sortLabels.owners"),
    status: () => translate("studio.rag.sortLabels.status"),
    lastSyncTime: () => translate("studio.rag.sortLabels.lastSyncTime"),
    source: () => translate("studio.rag.sortLabels.source"),
    updatedAt: () => translate("studio.rag.sortLabels.updatedAt"),
  },
  status: {
    active: () => translate("studio.rag.status.active"),
    draft: () => translate("studio.rag.status.draft"),
    failed: () => translate("studio.rag.status.failed"),
    pending: () => translate("studio.rag.status.pending"),
  },
  tabs: {
    collections: () => translate("studio.rag.tabs.collections"),
    dataSources: () => translate("studio.rag.tabs.dataSources"),
  },
  toasts: {
    approveError: () => translate("studio.rag.toasts.approveError"),
    approveSuccess: () => translate("studio.rag.toasts.approveSuccess"),
    rejectError: () => translate("studio.rag.toasts.rejectError"),
    rejectSuccess: () => translate("studio.rag.toasts.rejectSuccess"),
  },
};
