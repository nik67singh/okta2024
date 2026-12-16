"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "@/components/ui/toast";
import {
  Accordion,
  Box,
  Link,
  MenuButton,
  MenuItem,
  Paragraph,
  Support,
} from "@okta/odyssey-react-mui";
import { MoreIcon } from "@okta/odyssey-react-mui/icons";

import { ResourceDetailsDrawer } from "@/components/common/details-drawer";
import { DetailsKeyValueItem } from "@/components/common/details-drawer/atoms/DetailsKeyValueItem";
import { DetailsKeyValueGrid } from "@/components/common/details-drawer/molecules/DetailsKeyValueGrid";
import {
  ListingPageTemplate,
  type ListingQueryResult,
} from "@/components/common/listing";
import { useNavigateWithReturnTo } from "@/components/common/navigation/useReturnTo";
import { apiClient, TransitionStatus } from "@/lib/apiClient";
import { isRagStatusEditable } from "@/types/studio-status";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { detailFromBody } from "@/lib/studioApi/studioFetch";
import { canApproveUdpRagResources } from "@/lib/rag-groups";
import { DismissibleCallout } from "@/components/common/feedback";
import { RejectReasonDialog } from "./reject-reason-dialog";
import { trackRagStatusChange } from "../../track-rag-status";
import { ragDashboardStyles } from "./styles";
import { ragDashboardTranslations } from "./translations";
import {
  buildCollectionColumns,
  buildDataSourceColumns,
  buildDataSourceRow,
  createOwnershipFilter,
  createSourceFilter,
  createStatusFilter,
  formatDate,
  formatOptionalValue,
  getOwner,
  getOwners,
  normalizeSourceType,
  StatusCell,
  type DataSourceRowConfig,
  type RagResourceRow,
} from "./listing-config";

export type RagDataSourceWire = {
  agent_count?: number;
  approved_at?: string | null;
  approved_by?: string | null;
  chunking_strategy?: string | null;
  classification?: string | null;
  collection_ids?: string[];
  connector_type?: string | null;
  connector_values?: Record<string, unknown> | null;
  created_at?: string | null;
  created_by?: string | null;
  description?: string | null;
  exclusion_filters?: string[] | null;
  id: string;
  last_synced_at?: string | null;
  name: string;
  owners?: string[];
  pii_handling?: string | null;
  tags?: string[] | null;
  status?: string | null;
  total_documents?: number;
  updated_at?: string | null;
  updated_by?: string | null;
  use_case?: string | null;
};

export type RagCollectionWire = {
  activated_at?: string | null;
  approved_at?: string | null;
  approved_by?: string | null;
  config?: { skill_ids?: string[] } | null;
  created_at?: string | null;
  created_by?: string | null;
  data_source_ids?: string[];
  description?: string | null;
  id: string;
  name: string;
  owners?: string[];
  skill_ids?: string[];
  status?: string | null;
  tags?: string[] | null;
  updated_at?: string | null;
  updated_by?: string | null;
  version?: number | string | null;
};

type RagConsumerBindingWire = {
  collection_id: string;
  consumer_kind: "agent" | "skill";
  consumer_name: string;
};

type SavedCollectionNotice = {
  name: string;
};

type RagListingData = {
  bindings: RagConsumerBindingWire[];
  collections: RagCollectionWire[];
  dataSources: RagDataSourceWire[];
};

const DEFAULT_LIST_QUERY_PARAMS = { limit: 500 };

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function asRecords<TRecord extends Record<string, unknown>>(value: unknown) {
  return Array.isArray(value) ? (value.filter(isRecord) as TRecord[]) : [];
}

function getBindingsByCollection(bindings: RagConsumerBindingWire[]) {
  const bindingsByCollection = new Map<string, string[]>();

  for (const binding of bindings) {
    const names = bindingsByCollection.get(binding.collection_id) ?? [];
    if (binding.consumer_name) names.push(binding.consumer_name);
    bindingsByCollection.set(binding.collection_id, names);
  }

  return bindingsByCollection;
}

function getDataSourcesById(dataSources: RagDataSourceWire[]) {
  return new Map(dataSources.map((dataSource) => [dataSource.id, dataSource]));
}

function getCollectionSkillIds(collection: RagCollectionWire) {
  return collection.skill_ids ?? collection.config?.skill_ids ?? [];
}

function getCollectionDataSourceNames(
  collection: RagCollectionWire,
  dataSourcesById: Map<string, RagDataSourceWire>,
): DataSourceRowConfig[] {
  return (collection.data_source_ids ?? []).map((dataSourceId) => {
    const dataSource = dataSourcesById.get(dataSourceId);
    return {
      dataSource,
      id: dataSourceId,
      name: dataSource?.name ?? dataSourceId,
    };
  });
}

function getCollectionSkillNames(
  collection: RagCollectionWire,
  bindingsByCollection: Map<string, string[]>,
) {
  const bindingNames = bindingsByCollection.get(collection.id) ?? [];
  if (bindingNames.length > 0) return bindingNames;

  return getCollectionSkillIds(collection);
}

function getCollectionsById(collections: RagCollectionWire[]) {
  return new Map(collections.map((collection) => [collection.id, collection]));
}

function useRagListingData(): ListingQueryResult<RagListingData> {
  const dataSources = apiClient.rag.useListDataSources(
    DEFAULT_LIST_QUERY_PARAMS,
  );
  const collections = apiClient.rag.useListCollections(
    DEFAULT_LIST_QUERY_PARAMS,
  );
  const bindings = apiClient.rag.useListConsumerBindings();

  return {
    data: {
      bindings: asRecords<RagConsumerBindingWire>(bindings.data),
      collections: asRecords<RagCollectionWire>(collections.data),
      dataSources: asRecords<RagDataSourceWire>(dataSources.data),
    },
    error: dataSources.error ?? collections.error ?? bindings.error,
    isError: Boolean(
      dataSources.isError || collections.isError || bindings.isError,
    ),
    isFetching: Boolean(
      dataSources.isFetching || collections.isFetching || bindings.isFetching,
    ),
    isLoading: Boolean(
      dataSources.isLoading || collections.isLoading || bindings.isLoading,
    ),
    refetch: () =>
      Promise.all([
        dataSources.refetch?.(),
        collections.refetch?.(),
        bindings.refetch?.(),
      ]),
  };
}

function mapDataSourceRows(data: RagListingData): RagResourceRow[] {
  const collectionsById = getCollectionsById(data.collections);

  return data.dataSources.map((source) => {
    const collectionId = source.collection_ids?.[0];
    const collection = collectionId
      ? collectionsById.get(collectionId)
      : undefined;

    return buildDataSourceRow(source, collection?.name);
  });
}

function mapCollectionRows(data: RagListingData): RagResourceRow[] {
  const bindingsByCollection = getBindingsByCollection(data.bindings);
  const dataSourcesById = getDataSourcesById(data.dataSources);

  return data.collections.map((collection) => {
    const skillNames = getCollectionSkillNames(
      collection,
      bindingsByCollection,
    );
    const dataSourceNames = getCollectionDataSourceNames(
      collection,
      dataSourcesById,
    );

    return {
      agentCount: skillNames.length,
      collection,
      collectionName: collection.name,
      createdAt: collection.created_at,
      createdBy: collection.created_by,
      dataSourceCount: dataSourceNames.length,
      dataSourceNames,
      description: collection.description ?? "",
      documentCount: 0,
      id: collection.id,
      kind: "collection",
      name: collection.name,
      owner: getOwner(collection.owners, collection.created_by),
      owners: getOwners(collection.owners, collection.created_by),
      skillNames,
      sourceType: ragDashboardTranslations.common.notAvailable(),
      status: collection.status ?? ragDashboardTranslations.common.unknown(),
      tags: collection.tags,
      updatedAt: collection.updated_at,
      updatedBy: collection.updated_by,
      version: collection.version,
    };
  });
}

function formatDetailValue(value: unknown): string {
  if (value === undefined || value === null || value === "") {
    return ragDashboardTranslations.common.notAvailable();
  }

  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }

  return JSON.stringify(value);
}

function DetailPillList({ items }: { items?: string[] | null }) {
  const filteredItems = items?.filter(Boolean) ?? [];

  if (filteredItems.length === 0) {
    return (
      <Paragraph>{ragDashboardTranslations.common.notAvailable()}</Paragraph>
    );
  }

  return (
    <Box
      component="ul"
      sx={ragDashboardStyles.pillList}
    >
      {filteredItems.map((item) => (
        <Box
          component="li"
          key={item}
          sx={ragDashboardStyles.pillListItem}
        >
          <Support>{item}</Support>
        </Box>
      ))}
    </Box>
  );
}

function DetailCommaList({ items }: { items?: string[] | null }) {
  const filteredItems = items?.filter(Boolean) ?? [];

  if (filteredItems.length === 0) {
    return ragDashboardTranslations.common.notAvailable();
  }

  return filteredItems.join(", ");
}

function ConnectorValuesList({
  values,
}: {
  values?: Record<string, unknown> | null;
}) {
  const entries = Object.entries(values ?? {});

  if (entries.length === 0) {
    return (
      <Paragraph>{ragDashboardTranslations.common.notAvailable()}</Paragraph>
    );
  }

  return (
    <Box
      component="dl"
      sx={ragDashboardStyles.connectorValuesList}
    >
      {entries.map(([key, value]) => (
        <Box
          component="div"
          key={key}
          sx={ragDashboardStyles.connectorValuesListItem}
        >
          <Support>{key}</Support>
          <Paragraph>{formatDetailValue(value)}</Paragraph>
        </Box>
      ))}
    </Box>
  );
}

function DataSourceDrawerDetails({ row }: { row: RagResourceRow }) {
  const dataSource = row.dataSource;

  return (
    <DetailsKeyValueGrid>
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.description()}
        span="full"
        value={formatOptionalValue(row.description)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.status()}
        value={<StatusCell status={row.status} />}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.lastUpdated()}
        value={formatDate(row.updatedAt)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.sourceType()}
        value={row.sourceType}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.classification()}
        value={formatOptionalValue(dataSource?.classification)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.piiHandling()}
        value={formatOptionalValue(dataSource?.pii_handling)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.chunking()}
        value={formatOptionalValue(dataSource?.chunking_strategy)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.owner()}
        value={<DetailCommaList items={row.owners} />}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.collection()}
        value={formatOptionalValue(row.collectionName)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.createdBy()}
        value={formatOptionalValue(dataSource?.created_by)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.createdAt()}
        value={formatDate(dataSource?.created_at)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.updatedBy()}
        value={formatOptionalValue(dataSource?.updated_by)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.approvedBy()}
        value={formatOptionalValue(dataSource?.approved_by)}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.connectorValues()}
        span="full"
        value={<ConnectorValuesList values={dataSource?.connector_values} />}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.tags()}
        span="full"
        value={<DetailPillList items={dataSource?.tags} />}
      />
      <DetailsKeyValueItem
        label={ragDashboardTranslations.drawer.exclusionFilters()}
        span="full"
        value={<DetailPillList items={dataSource?.exclusion_filters} />}
      />
    </DetailsKeyValueGrid>
  );
}

function CollectionDisclosureSection({
  children,
  label,
}: {
  children: ReactNode;
  label: string;
}) {
  return (
    <Accordion
      isDefaultExpanded
      label={label}
      variant="default"
    >
      {children}
    </Accordion>
  );
}

// One accordion per linked data source, collapsed until opened, with the fields
// that identify how it is ingested. A source missing from the loaded list shows
// its id and N/A for every field.
function CollectionDataSourceList({
  dataSources,
}: {
  dataSources: DataSourceRowConfig[];
}) {
  if (dataSources.length === 0) {
    return (
      <Paragraph>{ragDashboardTranslations.common.notAvailable()}</Paragraph>
    );
  }

  return (
    <Box sx={ragDashboardStyles.dataSourceAccordions}>
      {dataSources.map(({ dataSource, id, name }) => (
        <Accordion
          key={id}
          label={name}
          variant="default"
        >
          <Box sx={ragDashboardStyles.dataSourceDetails}>
            <DetailsKeyValueGrid>
              <DetailsKeyValueItem
                label={ragDashboardTranslations.drawer.sourceType()}
                span="full"
                value={formatOptionalValue(
                  dataSource && normalizeSourceType(dataSource.connector_type),
                )}
              />
              <DetailsKeyValueItem
                label={ragDashboardTranslations.drawer.classification()}
                span="full"
                value={formatOptionalValue(dataSource?.classification)}
              />
              <DetailsKeyValueItem
                label={ragDashboardTranslations.drawer.piiHandling()}
                span="full"
                value={formatOptionalValue(dataSource?.pii_handling)}
              />
              <DetailsKeyValueItem
                label={ragDashboardTranslations.drawer.connectorValues()}
                span="full"
                value={
                  <ConnectorValuesList values={dataSource?.connector_values} />
                }
              />
            </DetailsKeyValueGrid>
          </Box>
        </Accordion>
      ))}
    </Box>
  );
}

function CollectionDrawerDetails({ row }: { row: RagResourceRow }) {
  return (
    <>
      <DetailsKeyValueGrid>
        <DetailsKeyValueItem
          label={ragDashboardTranslations.drawer.description()}
          span="full"
          value={formatOptionalValue(row.description)}
        />
        <DetailsKeyValueItem
          label={ragDashboardTranslations.drawer.status()}
          span="full"
          value={<StatusCell status={row.status} />}
        />
        <DetailsKeyValueItem
          label={ragDashboardTranslations.drawer.owner()}
          span="full"
          value={formatOptionalValue(row.owner)}
        />
        <DetailsKeyValueItem
          label={ragDashboardTranslations.drawer.lastUpdated()}
          span="full"
          value={formatDate(row.updatedAt)}
        />
      </DetailsKeyValueGrid>
      <Box sx={ragDashboardStyles.drawerSections}>
        <CollectionDisclosureSection
          label={ragDashboardTranslations.drawer.dataSourcesWithCount(
            row.dataSourceCount,
          )}
        >
          <CollectionDataSourceList dataSources={row.dataSourceNames} />
        </CollectionDisclosureSection>
      </Box>
    </>
  );
}

// Only draft and failed data sources can be edited, and only by their owners.
// Pending and active rows are read-only until they resolve.
// Super admins bypass ownership checks and can edit any draft or failed data source, so they can fix issues for other users.
// so the drawer and row menu must match that override.
function canEditDataSource(
  row: RagResourceRow | undefined,
  owns: ReturnType<typeof useCapabilityContext>["owns"],
  isSuperAdmin: boolean,
): boolean {
  if (!row || !isRagStatusEditable(row.status)) return false;
  return isSuperAdmin || owns("udp_data_source", row.id);
}

// Only draft collections are editable; every other status is locked. Super
// admins bypass the ownership check, matching the collection PATCH endpoint,
// so they can fix drafts for other users. Used by the row menu.
function canEditCollection(
  row: RagResourceRow | undefined,
  owns: ReturnType<typeof useCapabilityContext>["owns"],
  isSuperAdmin: boolean,
): boolean {
  if (!row || row.status !== TransitionStatus.draft) return false;
  return isSuperAdmin || owns("udp_data_collection", row.id);
}

// Rendered in the listing's own "actions" column, which the shared listing
// table keeps pinned to the right edge while the other columns scroll.
function RowActionsMenu({
  children,
  row,
}: {
  children: ReactNode;
  row: RagResourceRow;
}) {
  return (
    <MenuButton
      ariaLabel={ragDashboardTranslations.actions.menuAriaLabel(row.name)}
      buttonVariant="floating"
      endIcon={<MoreIcon />}
      menuAlignment="right"
      size="small"
    >
      {children}
    </MenuButton>
  );
}

function DataActions({
  isApproving,
  onApprove,
  onOpenDetails,
  onRequestReject,
  row,
}: {
  isApproving: boolean;
  onApprove: (row: RagResourceRow) => void;
  onOpenDetails: (row: RagResourceRow) => void;
  onRequestReject: (row: RagResourceRow) => void;
  row: RagResourceRow;
}) {
  const navigateWithReturnTo = useNavigateWithReturnTo();
  const { owns, isSuperAdmin } = useCapabilityContext();
  const { permissions } = useAuthContext();
  const canEdit = canEditDataSource(row, owns, isSuperAdmin);
  const canApprove =
    canApproveUdpRagResources(permissions, isSuperAdmin) &&
    row.status === TransitionStatus.pending_review;

  return (
    <>
      <MenuItem onClick={() => onOpenDetails(row)}>
        {ragDashboardTranslations.actions.viewDataSource()}
      </MenuItem>
      <MenuItem
        isDisabled={!canEdit}
        onClick={() =>
          navigateWithReturnTo("/udp-rag/sources/" + row.id + "/edit")
        }
      >
        {ragDashboardTranslations.actions.edit()}
      </MenuItem>
      {canApprove && (
        <>
          <MenuItem
            isDisabled={isApproving}
            onClick={() => onApprove(row)}
          >
            {ragDashboardTranslations.actions.approve()}
          </MenuItem>
          <MenuItem onClick={() => onRequestReject(row)}>
            {ragDashboardTranslations.actions.reject()}
          </MenuItem>
        </>
      )}
    </>
  );
}

function CollectionActions({ row }: { row: RagResourceRow }) {
  const navigateWithReturnTo = useNavigateWithReturnTo();
  const { owns, isSuperAdmin } = useCapabilityContext();
  const canEdit = canEditCollection(row, owns, isSuperAdmin);

  return (
    <MenuItem
      isDisabled={!canEdit}
      onClick={() =>
        navigateWithReturnTo("/udp-rag/collections/" + row.id + "/edit")
      }
    >
      {ragDashboardTranslations.actions.edit()}
    </MenuItem>
  );
}

export function DataDashboard() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const navigateWithReturnTo = useNavigateWithReturnTo();
  const queryClient = useQueryClient();
  const [savedDataSource, setSavedDataSource] = useState<{
    id?: string;
    name: string;
  }>();

  // The editor sends the saved name and id in the URL once. Keep them in state,
  // then strip them so a reload does not show the notice again.
  useEffect(() => {
    const name = searchParams.get("datasource-name");
    if (!name) return;

    const id = searchParams.get("datasource-id") ?? undefined;
    // Keep the same object when nothing changed, so a re-run of this effect
    // (for example from a new router reference) does not re-render again.
    setSavedDataSource((current) =>
      current?.name === name && current.id === id ? current : { id, name },
    );
    const nextParams = new URLSearchParams(searchParams.toString());
    nextParams.delete("datasource-name");
    nextParams.delete("datasource-id");
    const query = nextParams.toString();
    router.replace(query ? `${pathname}?${query}` : pathname);
  }, [pathname, router, searchParams]);
  const [selectedDataSource, setSelectedDataSource] =
    useState<RagResourceRow>();
  // Same cached queries the table reads, so the saved row is found without
  // another request. The name links to the drawer only once the row is loaded.
  const listedDataSources = apiClient.rag.useListDataSources(
    DEFAULT_LIST_QUERY_PARAMS,
  ).data;
  const listedCollections = apiClient.rag.useListCollections(
    DEFAULT_LIST_QUERY_PARAMS,
  ).data;
  const savedDataSourceRow = useMemo(() => {
    if (!savedDataSource?.id) return undefined;
    const source = asRecords<RagDataSourceWire>(listedDataSources).find(
      (item) => item.id === savedDataSource.id,
    );
    if (!source) return undefined;
    return mapDataSourceRows({
      bindings: [],
      collections: asRecords<RagCollectionWire>(listedCollections),
      dataSources: [source],
    })[0];
  }, [listedCollections, listedDataSources, savedDataSource]);
  const [selectedCollection, setSelectedCollection] =
    useState<RagResourceRow>();
  const [approvingRowId, setApprovingRowId] = useState<string>();
  const [rejectTarget, setRejectTarget] = useState<RagResourceRow>();
  const [isRejecting, setIsRejecting] = useState(false);
  const [savedCollectionNotice, setSavedCollectionNotice] =
    useState<SavedCollectionNotice>();
  const { isSuperAdmin, owns } = useCapabilityContext();
  const transitionDataSource = apiClient.rag.useTransitionDataSource();

  const refreshListings = useCallback(
    () => queryClient.invalidateQueries({ queryKey: ["studio", "rag"] }),
    [queryClient],
  );
  // mutateAsync is stable across renders, so it is safe as a memo dependency.
  const transitionDataSourceStatus = transitionDataSource.transitionDataSource;

  useEffect(() => {
    const collectionName = searchParams.get("collection-name");
    if (!collectionName) return;

    // A create/edit just saved this collection; the provider keeps results
    // fresh for 60s, so refetch the RAG queries to show the change.
    void queryClient.invalidateQueries({ queryKey: ["studio", "rag"] });
    setSavedCollectionNotice((currentNotice) =>
      currentNotice?.name === collectionName
        ? currentNotice
        : { name: collectionName },
    );
    const nextParams = new URLSearchParams(searchParams.toString());
    nextParams.delete("collection-name");
    const nextUrl = nextParams.toString()
      ? `${pathname}?${nextParams.toString()}`
      : pathname;
    router.replace(nextUrl);
  }, [pathname, queryClient, router, searchParams]);

  const handleApprove = useCallback(
    async (row: RagResourceRow) => {
      setApprovingRowId(row.id);
      try {
        await transitionDataSourceStatus({
          dsId: row.id,
          body: { status: TransitionStatus.approved },
        });
        trackRagStatusChange(
          "data_source",
          row.id,
          row.dataSource?.status,
          TransitionStatus.approved,
        );
        toast.success(ragDashboardTranslations.toasts.approveSuccess());
        await refreshListings();
      } catch (error) {
        toast.error(
          detailFromBody(error, ragDashboardTranslations.toasts.approveError()),
        );
      } finally {
        setApprovingRowId(undefined);
      }
    },
    [refreshListings, transitionDataSourceStatus],
  );

  const handleReject = async (reason: string) => {
    if (!rejectTarget) return;
    setIsRejecting(true);
    try {
      await transitionDataSourceStatus({
        dsId: rejectTarget.id,
        body: { status: TransitionStatus.rejected, reason },
      });
      trackRagStatusChange(
        "data_source",
        rejectTarget.id,
        rejectTarget.dataSource?.status,
        TransitionStatus.rejected,
      );
      toast.success(ragDashboardTranslations.toasts.rejectSuccess());
      setRejectTarget(undefined);
      await refreshListings();
    } catch (error) {
      toast.error(
        detailFromBody(error, ragDashboardTranslations.toasts.rejectError()),
      );
    } finally {
      setIsRejecting(false);
    }
  };

  const dataSourceColumns = useMemo(
    () =>
      buildDataSourceColumns({
        onOpenDataSource: setSelectedDataSource,
        renderActions: (row) => (
          <RowActionsMenu row={row}>
            <DataActions
              isApproving={approvingRowId === row.id}
              onApprove={handleApprove}
              onOpenDetails={setSelectedDataSource}
              onRequestReject={setRejectTarget}
              row={row}
            />
          </RowActionsMenu>
        ),
      }),
    [approvingRowId, handleApprove],
  );
  const collectionColumns = useMemo(
    () =>
      buildCollectionColumns({
        onOpenCollection: setSelectedCollection,
        renderActions: (row) => (
          <RowActionsMenu row={row}>
            <CollectionActions row={row} />
          </RowActionsMenu>
        ),
      }),
    [],
  );

  const connectorsQuery = apiClient.rag.useListConnectors();
  const sourceOptions = useMemo(
    () =>
      (connectorsQuery.data ?? []).map((connector) => ({
        label: connector.name,
        value: connector.source_type,
      })),
    [connectorsQuery.data],
  );

  const dataSourceFilters = useCallback(
    () => [
      createStatusFilter("dataSourceStatus"),
      createSourceFilter("dataSourceSource", sourceOptions),
      createOwnershipFilter(
        "dataSourceOwnership",
        "udp_data_source",
        ragDashboardTranslations.common.myDataSources(),
        owns,
      ),
    ],
    [owns, sourceOptions],
  );

  const collectionFilters = useCallback(
    () => [
      createStatusFilter("collectionStatus"),
      createOwnershipFilter(
        "collectionOwnership",
        "udp_data_collection",
        ragDashboardTranslations.common.myCollections(),
        owns,
      ),
    ],
    [owns],
  );

  return (
    <>
      <ListingPageTemplate<RagResourceRow, RagListingData>
        description={ragDashboardTranslations.page.description()}
        isFullWidth
        notice={
          savedCollectionNotice ? (
            <DismissibleCallout
              closeLabel={ragDashboardTranslations.savedNotice.closeCollection()}
              onClose={() => setSavedCollectionNotice(undefined)}
              role="status"
              severity="success"
              testId="collection-saved-notice"
              text={ragDashboardTranslations.savedNotice.collectionMessage(
                savedCollectionNotice.name,
              )}
            />
          ) : savedDataSource ? (
            <DismissibleCallout
              closeLabel={ragDashboardTranslations.savedNotice.close()}
              onClose={() => setSavedDataSource(undefined)}
              role="status"
              severity="success"
              testId="data-source-saved-notice"
            >
              <Paragraph>
                {ragDashboardTranslations.savedNotice.prefix()}
                {savedDataSourceRow ? (
                  <Link
                    href="#"
                    onClick={(event) => {
                      event.preventDefault();
                      setSelectedDataSource(savedDataSourceRow);
                    }}
                  >
                    {`"${savedDataSource.name}"`}
                  </Link>
                ) : (
                  `"${savedDataSource.name}"`
                )}
                {ragDashboardTranslations.savedNotice.suffix()}
              </Paragraph>
            </DismissibleCallout>
          ) : undefined
        }
        primaryAction={{
          label: ragDashboardTranslations.actions.addDataSource(),
          onClick: () => navigateWithReturnTo("/udp-rag/sources/new"),
        }}
        secondaryActions={[
          {
            label: ragDashboardTranslations.actions.createCollection(),
            onClick: () => navigateWithReturnTo("/udp-rag/collections/new"),
          },
        ]}
        tabQueryParam="tab"
        tabs={[
          {
            columns: dataSourceColumns,
            density: "comfortable",
            emptyState: {
              description:
                ragDashboardTranslations.page.emptyDataSourcesDescription(),
              primaryAction: {
                label: ragDashboardTranslations.actions.addDataSource(),
                onClick: () => navigateWithReturnTo("/udp-rag/sources/new"),
              },
              title: ragDashboardTranslations.page.emptyDataSourcesTitle(),
            },
            errorState: {
              description: ragDashboardTranslations.page.errorDescription(),
              title: ragDashboardTranslations.page.errorTitle(),
            },
            filters: dataSourceFilters,
            getRowId: (row) => row.id,
            id: "data-sources",
            label: ragDashboardTranslations.tabs.dataSources(),
            noResultsState: {
              description: ragDashboardTranslations.page.noResultsDescription(),
              title: ragDashboardTranslations.page.noResultsTitle(),
            },
            pagination: { pageSize: 10 },
            search: {
              label: ragDashboardTranslations.page.searchDataSources(),
            },
            source: {
              selectRows: mapDataSourceRows,
              type: "query",
              useList: useRagListingData,
            },
          },
          {
            columns: collectionColumns,
            density: "comfortable",
            emptyState: {
              description:
                ragDashboardTranslations.page.emptyCollectionsDescription(),
              primaryAction: {
                label: ragDashboardTranslations.actions.createCollection(),
                onClick: () => navigateWithReturnTo("/udp-rag/collections/new"),
              },
              title: ragDashboardTranslations.page.emptyCollectionsTitle(),
            },
            errorState: {
              description: ragDashboardTranslations.page.errorDescription(),
              title: ragDashboardTranslations.page.errorTitle(),
            },
            filters: collectionFilters,
            getRowId: (row) => row.id,
            id: "collections",
            label: ragDashboardTranslations.tabs.collections(),
            noResultsState: {
              description: ragDashboardTranslations.page.noResultsDescription(),
              title: ragDashboardTranslations.page.noResultsTitle(),
            },
            pagination: { pageSize: 10 },
            search: {
              label: ragDashboardTranslations.page.searchCollections(),
            },
            source: {
              selectRows: mapCollectionRows,
              type: "query",
              useList: useRagListingData,
            },
          },
        ]}
        title={ragDashboardTranslations.page.title()}
      />
      <ResourceDetailsDrawer<unknown, RagResourceRow, RagResourceRow>
        isOpen={Boolean(selectedDataSource)}
        onClose={() => setSelectedDataSource(undefined)}
        primaryAction={{
          isDisabled: !canEditDataSource(
            selectedDataSource,
            owns,
            isSuperAdmin,
          ),
          label: ragDashboardTranslations.drawer.editDataSource(),
          onClick: () => {
            if (!selectedDataSource) return;
            navigateWithReturnTo(
              "/udp-rag/sources/" + selectedDataSource.id + "/edit",
            );
          },
        }}
        renderDetails={(row) => <DataSourceDrawerDetails row={row} />}
        source={{ data: selectedDataSource, type: "data" }}
        title={(state) =>
          state.data?.name ?? ragDashboardTranslations.drawer.titleFallback()
        }
        size="lg"
      />
      <ResourceDetailsDrawer<unknown, RagResourceRow, RagResourceRow>
        isOpen={Boolean(selectedCollection)}
        onClose={() => setSelectedCollection(undefined)}
        primaryAction={{
          isDisabled: !canEditCollection(
            selectedCollection,
            owns,
            isSuperAdmin,
          ),
          label: ragDashboardTranslations.drawer.editCollection(),
          onClick: () => {
            if (!selectedCollection) return;
            navigateWithReturnTo(
              "/udp-rag/collections/" + selectedCollection.id + "/edit",
            );
          },
        }}
        renderDetails={(row) => <CollectionDrawerDetails row={row} />}
        secondaryAction={{
          label: ragDashboardTranslations.drawer.cancel(),
          onClick: () => setSelectedCollection(undefined),
        }}
        source={{ data: selectedCollection, type: "data" }}
        title={(state) =>
          state.data?.name ??
          ragDashboardTranslations.drawer.collectionTitleFallback()
        }
        size="lg"
      />
      <RejectReasonDialog
        isOpen={Boolean(rejectTarget)}
        isSubmitting={isRejecting}
        onClose={() => setRejectTarget(undefined)}
        onSubmit={handleReject}
      />
    </>
  );
}
