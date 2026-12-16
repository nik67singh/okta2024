"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Banner,
  Box,
  Button,
  CircularProgress,
  ScreenReaderText,
  Toast,
  ToastStack,
} from "@okta/odyssey-react-mui";
import { DetailPageTemplate } from "@/components/common/detail-page";
import { useReturnTo } from "@/components/common/navigation/useReturnTo";
import { DefineOwnershipStep } from "@/components/common/ownership/DefineOwnershipStep";
import { toOwnershipPayload } from "@/components/common/ownership/owners";
import { apiClient, TransitionStatus } from "@/lib/apiClient";
import { detailFromBody } from "@/lib/studioApi/studioFetch";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { trackRagStatusChange } from "../../../track-rag-status";
import { DataSourcesSection, SetupSection } from "../sections";
import { DATA_SOURCES_LIST_QUERY_PARAMS } from "../constants";
import { collectionTranslations as t } from "../translations";
import type { CollectionDraft, SetupErrors, SetupField } from "../types";
import { collectionFormStyles as styles } from "./CollectionForm.styles";

function hasStringId(value: unknown): value is { id: string } {
  return (
    typeof value === "object" &&
    value !== null &&
    "id" in value &&
    typeof (value as { id?: unknown }).id === "string"
  );
}

// The transition response has no declared model, so read the status defensively.
function statusFrom(collection: unknown): string | undefined {
  if (
    !collection ||
    typeof collection !== "object" ||
    !("status" in collection)
  )
    return undefined;
  return typeof collection.status === "string" ? collection.status : undefined;
}

type CollectionFormProps = {
  mode?: "create" | "edit";
  // Required in edit mode: the collection being edited, including its id.
  initialData?: CollectionDraft & { id: string };
};

const emptyInitialData: CollectionDraft = {
  description: "",
  name: "",
  owners: [],
  selectedDataSourceIds: [],
};

export function CollectionForm({
  mode = "create",
  initialData,
}: CollectionFormProps) {
  const isEdit = mode === "edit";
  const queryClient = useQueryClient();
  // The dashboard passes its full tab + filter state in returnTo; use it for
  // back and post-save navigation instead of a bare path that drops filters.
  const { navigateBack, returnTo } = useReturnTo(
    "/udp-rag",
    "/udp-rag?tab=collections",
  );
  const { user, isLoading } = useAuthContext();
  const { refresh: refreshCapabilities } = useCapabilityContext();
  const [data, setData] = useState<CollectionDraft>(
    initialData ?? emptyInitialData,
  );
  const [errors, setErrors] = useState<SetupErrors>({});
  // Which footer action is running, so only that button shows a spinner while
  // every button stays disabled. The ref blocks a second click in the same tick,
  // before state has updated.
  const [pendingAction, setPendingAction] = useState<"draft" | "submit">();
  const isSaving = pendingAction !== undefined;
  const isActionRunning = useRef(false);
  const [notification, setNotification] = useState<{
    id: number;
    severity: "success" | "error";
    text: string;
  } | null>(null);
  const notificationSequence = useRef(0);
  // Id of the collection being saved. Edit starts with it; create gets it from
  // the first save, so a retry after a failed transition updates that draft
  // instead of creating a second collection.
  const savedCollectionId = useRef<string | undefined>(initialData?.id);
  const createCollectionMutation = apiClient.rag.useCreateCollection();
  const updateCollectionMutation = apiClient.rag.useUpdateCollection();
  // Same query key DataSourcesSection uses, so React Query dedupes the
  // request instead of issuing it twice.
  const activeSourcesQuery = apiClient.rag.useListDataSources(
    DATA_SOURCES_LIST_QUERY_PARAMS,
  );
  const transitionCollectionMutation = apiClient.rag.useTransitionCollection({
    // The transition changes the status after persist() refreshed the cache,
    // so refresh again; otherwise a fresh cache could still report the old
    // status (e.g. reopening Edit on a collection that is no longer a draft).
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["studio", "rag"] }),
  });

  const updateData = useCallback((update: Partial<CollectionDraft>) => {
    setData((previous) => ({ ...previous, ...update }));
  }, []);

  // Stable identity: the shared ownership step re-runs its primary-owner effect
  // whenever this callback changes.
  const handleOwnersChange = useCallback(
    (owners: CollectionDraft["owners"]) => updateData({ owners }),
    [updateData],
  );

  const clearSetupError = useCallback((field: SetupField) => {
    setErrors((previous) => ({ ...previous, [field]: undefined }));
  }, []);

  const dismissNotification = useCallback(() => setNotification(null), []);

  // Name, description, and at least one owner are required to save a draft;
  // data sources can be added later, since the API accepts an empty
  // data_source_ids list.
  const canSaveDraft = useMemo(
    () =>
      Boolean(data.name.trim()) &&
      Boolean(data.description.trim()) &&
      data.owners.length > 0,
    [data.description, data.name, data.owners.length],
  );

  const activeSourceIds = useMemo(() => {
    if (!Array.isArray(activeSourcesQuery.data)) return new Set<string>();
    return new Set(
      activeSourcesQuery.data.filter(hasStringId).map((source) => source.id),
    );
  }, [activeSourcesQuery.data]);

  // Submitting additionally requires at least one selected data source, since
  // a submitted collection is expected to be ready for use - and every
  // selected source must currently be active. An Edit draft can be prefilled
  // with a source that was active when linked but has since changed status;
  // the dcc_membership_guard DB trigger rejects draft -> pending_review in
  // that case, so this keeps the button disabled instead of surfacing that
  // as a post-PATCH transition failure.
  const canSubmit = useMemo(
    () =>
      canSaveDraft &&
      !activeSourcesQuery.isLoading &&
      !activeSourcesQuery.isError &&
      data.selectedDataSourceIds.length > 0 &&
      data.selectedDataSourceIds.every((id) => activeSourceIds.has(id)),
    [
      activeSourceIds,
      activeSourcesQuery.isError,
      activeSourcesQuery.isLoading,
      canSaveDraft,
      data.selectedDataSourceIds,
    ],
  );

  const validateSetup = useCallback((): boolean => {
    const nextErrors: SetupErrors = {
      description: data.description.trim()
        ? undefined
        : t.validation.description(),
      name: data.name.trim() ? undefined : t.validation.name(),
    };
    setErrors(nextErrors);

    const hasOwner = data.owners.length > 0;
    if (!hasOwner) {
      setNotification({
        id: ++notificationSequence.current,
        severity: "error",
        text: t.validation.owners(),
      });
    }

    return !Object.values(nextErrors).some(Boolean) && hasOwner;
  }, [data.description, data.name, data.owners.length]);

  const persist = useCallback(async (): Promise<{ id: string }> => {
    const body = {
      description: data.description.trim(),
      name: data.name.trim(),
      owners: toOwnershipPayload(data.owners),
      data_source_ids: data.selectedDataSourceIds,
    };
    const existingId = savedCollectionId.current;

    const saved = (
      existingId
        ? await updateCollectionMutation.updateCollection({
            collectionId: existingId,
            body,
          })
        : await createCollectionMutation.createCollection(body)
    ) as {
      id: string;
    };

    if (!existingId) {
      savedCollectionId.current = saved.id;
    }
    await refreshCapabilities();

    await queryClient.invalidateQueries({ queryKey: ["studio", "rag"] });
    return saved;
  }, [
    createCollectionMutation,
    data,
    queryClient,
    refreshCapabilities,
    updateCollectionMutation,
  ]);

  // After a successful save, navigate to the list tab with the saved name in a
  // query param on the return URL, read and cleared there to show a one-time
  // success banner.
  const navigateToCollectionsList = useCallback(() => {
    // "Create collection" is available from either tab, so returnTo may point
    // at Data sources; always land on the tab that lists the saved collection.
    navigateBack({
      tab: "collections",
      "collection-name": data.name.trim(),
    });
  }, [data.name, navigateBack]);

  const handleSaveDraft = useCallback(async () => {
    if (isActionRunning.current || !validateSetup()) return;
    isActionRunning.current = true;
    setPendingAction("draft");
    try {
      await persist();
      navigateToCollectionsList();
    } catch (error) {
      setNotification({
        id: ++notificationSequence.current,
        severity: "error",
        text: detailFromBody(error, t.toasts.draftError()),
      });
      isActionRunning.current = false;
      setPendingAction(undefined);
    }
  }, [navigateToCollectionsList, persist, validateSetup]);

  // Submitting saves, then moves the collection to review. The create POST
  // always returns status "draft"; only the transition call actually advances
  // it, and the backend's auto-approve walk
  // (draft -> pending_review -> approved -> active) runs inside that single
  // request.
  const handleSubmit = useCallback(async () => {
    if (isActionRunning.current || !validateSetup()) return;
    isActionRunning.current = true;
    setPendingAction("submit");
    try {
      const saved = await persist();
      const transitioned =
        await transitionCollectionMutation.transitionCollection({
          collectionId: saved.id,
          body: { status: TransitionStatus.pending_review },
        });
      // Report the status the server settled on: it walks a draft straight
      // through review to active, so the requested pending_review is not where
      // the collection ends up. Both create and edit start from a draft.
      trackRagStatusChange(
        "data_collection",
        saved.id,
        TransitionStatus.draft,
        statusFrom(transitioned) ?? TransitionStatus.pending_review,
      );
      navigateToCollectionsList();
    } catch (error) {
      setNotification({
        id: ++notificationSequence.current,
        severity: "error",
        text: detailFromBody(
          error,
          isEdit ? t.toasts.submitError() : t.toasts.createError(),
        ),
      });
      isActionRunning.current = false;
      setPendingAction(undefined);
    }
  }, [
    isEdit,
    navigateToCollectionsList,
    persist,
    transitionCollectionMutation,
    validateSetup,
  ]);

  return (
    <>
      <DetailPageTemplate
        backLink={{
          href: returnTo,
          label: t.title.backLink(),
        }}
        description={t.title.description(isEdit)}
        // Only create waits on the profile (to add the signed-in user as the
        // primary owner); the edit route shows its own loading state before it
        // renders this form.
        isLoading={!isEdit && isLoading}
        loadingLabel={t.loading.profile()}
        footer={
          <>
            {/* Announces the wait once; the spinner is the visual cue. */}
            <span
              aria-live="polite"
              role="status"
              style={{ display: "contents" }}
            >
              <ScreenReaderText>
                {isSaving ? t.actions.saving() : ""}
              </ScreenReaderText>
            </span>
            <Button
              isDisabled={isSaving || !canSaveDraft}
              label={t.actions.saveAsDraft()}
              onClick={handleSaveDraft}
              startIcon={
                pendingAction === "draft" ? <CircularProgress /> : undefined
              }
              variant="secondary"
            />
            <Button
              isDisabled={isSaving || !canSubmit}
              label={
                isEdit
                  ? t.actions.editCollection()
                  : t.actions.createCollection()
              }
              onClick={handleSubmit}
              startIcon={
                pendingAction === "submit" ? <CircularProgress /> : undefined
              }
              variant="primary"
            />
          </>
        }
        title={t.title.heading(isEdit)}
      >
        <Box sx={styles.sections}>
          <Box sx={styles.setupGroup}>
            <Banner
              role="status"
              severity="info"
              text={t.title.lockedNotice()}
            />
            <SetupSection
              data={data}
              errors={errors}
              onChange={updateData}
              onClearError={clearSetupError}
            />
          </Box>
          <DefineOwnershipStep
            copy={t.owners}
            currentUserEmail={user?.email}
            onOwnersChange={handleOwnersChange}
            owners={data.owners}
            showHeader={false}
          />
          <DataSourcesSection
            isMyDataSourcesDefault={!isEdit}
            onSelectionChange={(selectedDataSourceIds) =>
              updateData({ selectedDataSourceIds })
            }
            selectedDataSourceIds={data.selectedDataSourceIds}
          />
        </Box>
      </DetailPageTemplate>
      {notification ? (
        <ToastStack>
          <Toast
            key={notification.id}
            isDismissable
            isVisible
            onHide={dismissNotification}
            role={notification.severity === "error" ? "alert" : "status"}
            severity={notification.severity}
            text={notification.text}
          />
        </ToastStack>
      ) : null}
    </>
  );
}
