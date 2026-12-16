"use client";

import { useCallback, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Box,
  Callout,
  Paragraph,
  Toast,
  ToastStack,
} from "@okta/odyssey-react-mui";
import { SUCCESS_TOAST_AUTO_DISMISS_MS } from "@/components/common/feedback";
import {
  WorkflowStepperSkeleton,
  WorkflowStepperTemplate,
  workflowStepperTranslations,
  type WorkflowStepContext,
  type WorkflowStepDefinition,
  type WorkflowStepperLabels,
} from "@/components/common/workflow-stepper";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { parseBulkList } from "@/lib/form-validators";
import { useReturnTo } from "@/components/common/navigation/useReturnTo";
import { apiClient, TransitionStatus } from "@/lib/apiClient";
import { isRagStatusEditable } from "@/types/studio-status";
import type { DynamicFormSchema } from "@/types/dynamic-forms";
import { trackRagStatusChange } from "../../track-rag-status";
import {
  DEFAULT_DATA,
  FALLBACK_SOURCE_ICON,
  SOURCE_TYPE_ICON_MAP,
} from "./constants";
import { dataSourceEditorTranslations as t } from "./translations";
import { StepDefineData } from "./steps/define-data";
import { StepSourceSystem } from "./steps/source-system";
import { StepConfigureDataAccess } from "./steps/configure-data-access";
import { StepDataOwnership } from "./steps/data-ownership";
import { StepReview } from "./steps/review";
import {
  isMultiChoiceField,
  splitListValue,
  type ConnectorConfigField,
} from "./steps/source-system-config";
import type { SourceTypeOption, WizardData } from "./types";
import {
  hasFieldErrors,
  validateClassificationStep,
  validateDefineStep,
  validateOwnershipStep,
  validateConfigureDataAccessStep,
  validateSourceSystemStep,
  type DataSourceFieldErrors,
} from "./validation";

interface WizardProps {
  mode?: "add" | "edit";
  initialData?: Partial<WizardData> & {
    status?: string;
    rejectionReason?: string | null;
  };
  collectionId?: string;
  documentId?: string;
}

// Errors are shared across steps so each step can render its own field errors
// and the shared stepper can show the first failure in the step body.
type StepErrorsState = Record<string, DataSourceFieldErrors>;

export function DataSourceEditor({
  mode = "add",
  initialData,
  collectionId,
  documentId,
}: WizardProps = {}) {
  // Only a draft save that stays in the editor confirms here; saves that leave
  // confirm on the listing. Failures are thrown to the stepper's step error.
  const [isDraftSavedToastVisible, setIsDraftSavedToastVisible] =
    useState(false);
  // Carries the dashboard's full tab + filter state back through Cancel/back
  // and post-save navigation, instead of a bare "?tab=data-sources" that
  // would silently drop any filters the user had applied before navigating
  // here.
  const { navigateBack, returnTo } = useReturnTo(
    "/udp-rag",
    "/udp-rag?tab=data-sources",
  );
  const queryClient = useQueryClient();
  const transitionDataSource = apiClient.rag.useTransitionDataSource();
  const createDataSource = apiClient.rag.useCreateDataSource();
  const updateDataSource = apiClient.rag.useUpdateDataSource();
  const { user, isLoading } = useAuthContext();
  const { refresh: refreshCapabilities } = useCapabilityContext();
  const [fieldErrors, setFieldErrors] = useState<StepErrorsState>({});
  // The source step loads the connector schema for the current selection and
  // reports it here, so step validation always uses the schema on screen.
  const [connectorSchema, setConnectorSchema] = useState<
    { sourceType: string; schema: DynamicFormSchema } | undefined
  >(undefined);
  const [draftId, setDraftId] = useState<string | undefined>(documentId);
  // The prop is a snapshot from load, so track the status locally once a save
  // moves it. Otherwise a second save would repeat the rejected-to-draft move.
  const [status, setStatus] = useState(initialData?.status);
  const rejectionReason = initialData?.rejectionReason ?? null;
  const locked = mode === "edit" && !!status && !isRagStatusEditable(status);
  const isRejected = status === TransitionStatus.rejected;

  const initialWizardData = useMemo<WizardData>(
    () => ({
      ...DEFAULT_DATA,
      ...initialData,
      ...(collectionId ? { selectedCollection: collectionId } : {}),
      ownerEmails:
        mode === "add" && user?.email && !initialData?.ownerEmails?.length
          ? [user.email]
          : (initialData?.ownerEmails ?? DEFAULT_DATA.ownerEmails),
    }),
    // The stepper only reads initialData on mount, so this snapshot is taken
    // once the auth profile is ready and never recomputed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [isLoading],
  );

  const connectorsQuery = apiClient.rag.useListConnectors();
  // Rows from the connectors list map to the option shape the steps read.
  const sourceTypes = useMemo<SourceTypeOption[]>(
    () =>
      (connectorsQuery.data ?? []).map((c) => {
        const iconKey = c.ui_config?.icon ?? "";
        return {
          value: c.source_type,
          label: c.name || c.source_type,
          icon: SOURCE_TYPE_ICON_MAP[iconKey] ?? FALLBACK_SOURCE_ICON,
          fields: c.ui_config?.fields ?? [],
          uiConfig: c.ui_config ?? undefined,
          connectorId: c.id,
        };
      }),
    [connectorsQuery.data],
  );

  const persistDataSource = useCallback(
    async (data: WizardData): Promise<{ id: string }> => {
      const src = sourceTypes.find((s) => s.value === data.sourceType);
      if (!src) {
        // Throw so the stepper keeps the step open. Resolving here would let a
        // submit look successful without anything saved.
        throw new Error(t.errors.pickSourceSystem());
      }

      const validKeys = new Set(src.fields.map((f) => f.key));
      const connectorValues: Record<string, unknown> = {};
      for (const [key, value] of Object.entries(data.sourceConfig)) {
        if (!validKeys.has(key)) continue;

        const field = src.fields.find((f) => f.key === key);
        const fieldType = (field as ConnectorConfigField | undefined)?.type;
        if (
          fieldType === "bulk-list" ||
          fieldType === "add-list" ||
          (field && isMultiChoiceField(field))
        ) {
          let items: string[] = [];
          if (typeof value === "string") {
            items =
              fieldType === "bulk-list"
                ? parseBulkList(value, field?.csvDelimiter ?? "\n")
                : splitListValue(value);
          }
          connectorValues[key] = items;
        } else {
          connectorValues[key] = value;
        }
      }

      const payload = {
        connector_id: src.connectorId,
        connector_type: data.sourceType,
        name: data.sourceName.trim() || data.name.trim(),
        connector_values: connectorValues,
        pii_handling: data.piiPolicy,
        classification: data.classification,
        chunking_strategy: "smart",
        tags: data.customTags,
        owners: data.ownerEmails,
        exclusion_filters: data.exclusionFilters,
        use_case: data.description.trim() || null,
      };

      // An update keeps the id it already has; only a create returns a new one.
      let saved: { id: string };
      if (draftId) {
        await updateDataSource.updateDataSource({
          dsId: draftId,
          body: payload,
        });
        saved = { id: draftId };
      } else {
        saved = await createDataSource.createDataSource(payload);
        await refreshCapabilities();
      }
      setDraftId(saved.id);
      return saved;
    },
    [
      createDataSource,
      draftId,
      refreshCapabilities,
      sourceTypes,
      updateDataSource,
    ],
  );

  const labels = useMemo<WorkflowStepperLabels>(
    () => ({
      complete: t.actions.submitForReview(),
      next: workflowStepperTranslations.actions.next(),
      previous: workflowStepperTranslations.actions.previous(),
      retry: workflowStepperTranslations.actions.retry(),
      stepErrorTitle: workflowStepperTranslations.errors.title(),
    }),
    [],
  );

  const header = useMemo(
    () => ({
      backLink: {
        href: returnTo,
        label: t.title.backLink(),
      },
      description:
        mode === "edit" ? t.title.editDescription() : t.title.addDescription(),
      title: mode === "edit" ? t.title.edit() : t.title.add(),
    }),
    [mode, returnTo],
  );

  const setStepErrors = useCallback(
    (stepId: string, errors: DataSourceFieldErrors) => {
      setFieldErrors((current) => ({ ...current, [stepId]: errors }));
    },
    [],
  );

  const clearFieldError = useCallback(
    (stepId: string, field: keyof DataSourceFieldErrors) => {
      setFieldErrors((current) => {
        const stepErrors = current[stepId];
        if (!stepErrors?.[field]) return current;
        return { ...current, [stepId]: { ...stepErrors, [field]: undefined } };
      });
    },
    [],
  );

  // Validation runs on Next so the message shows next to the field. Draft
  // saving bypasses it, so drafts can be saved while still incomplete.
  const validateStep = useCallback(
    (stepId: string, errors: DataSourceFieldErrors) => {
      setStepErrors(stepId, errors);
      if (hasFieldErrors(errors)) throw new Error(t.errors.stepValidation());
    },
    [setStepErrors],
  );

  // Pure check used before Submit: returns the first step with errors, without
  // touching on-screen state, so the caller decides what to show.
  const findIncompleteStep = useCallback(
    (data: WizardData) => {
      const stepChecks: Array<{
        stepId: string;
        errors: DataSourceFieldErrors;
      }> = [
        {
          stepId: "define",
          errors: validateDefineStep(data, {
            nameRequired: t.define.nameRequired(),
          }),
        },
        {
          stepId: "source",
          errors: {
            ...validateSourceSystemStep(data, sourceTypes, {
              sourceTypeRequired: t.source.typeRequired(),
              connectorUnavailable: t.source.connectorUnavailable(),
            }),
            ...validateConfigureDataAccessStep(
              data,
              sourceTypes,
              connectorSchema?.sourceType === data.sourceType
                ? connectorSchema.schema
                : undefined,
            ),
          },
        },
        {
          stepId: "configure",
          errors: validateClassificationStep(data, {
            classificationRequired: t.classification.required(),
          }),
        },
        {
          stepId: "ownership",
          errors: validateOwnershipStep(data, {
            ownersRequired: t.ownership.required(),
          }),
        },
      ];
      return stepChecks.find((check) => hasFieldErrors(check.errors));
    },
    [connectorSchema, sourceTypes],
  );

  // Every save that leaves the editor goes back to the listing with the saved
  // name and id, and the listing shows the confirmation, as coworker skills
  // do. A toast raised here would unmount with this page before anyone saw it.
  const returnToListing = useCallback(
    (data: WizardData, id: string) => {
      // "Add data source" is available from either tab, so returnTo may point
      // at Collections; always land on the tab that lists the saved source.
      navigateBack({
        tab: "data-sources",
        "datasource-name": data.sourceName.trim() || data.name.trim(),
        "datasource-id": id,
      });
    },
    [navigateBack],
  );

  const handleDraftSave = useCallback(
    async (data: WizardData) => {
      // A save with no draft id is the first one, which creates the data source.
      const isFirstSave = !draftId;
      const saved = await persistDataSource(data);
      if (status === TransitionStatus.rejected) {
        await transitionDataSource.transitionDataSource({
          dsId: saved.id,
          body: { status: TransitionStatus.draft },
        });
        trackRagStatusChange(
          "data_source",
          saved.id,
          TransitionStatus.rejected,
          TransitionStatus.draft,
        );
        setStatus(TransitionStatus.draft);
      }
      await queryClient.invalidateQueries({ queryKey: ["studio", "rag"] });
      // The first save of a new data source ends the add flow; later saves keep
      // the user editing and confirm in place.
      if (isFirstSave && mode === "add") {
        returnToListing(data, saved.id);
        return;
      }
      setIsDraftSavedToastVisible(true);
    },
    [
      draftId,
      mode,
      persistDataSource,
      queryClient,
      returnToListing,
      status,
      transitionDataSource,
    ],
  );

  // Submit moves the data source to review, so it must not depend on the active
  // step having been validated. Earlier steps can become invalid after the user
  // goes back and changes a field, so every step is checked before persisting.
  const handleSubmit = useCallback(
    async (data: WizardData) => {
      const incomplete = findIncompleteStep(data);
      if (incomplete) {
        setStepErrors(incomplete.stepId, incomplete.errors);
        throw new Error(t.errors.stepValidation());
      }
      const saved = await persistDataSource(data);
      await transitionDataSource.transitionDataSource({
        dsId: saved.id,
        body: { status: TransitionStatus.pending_review },
      });
      // A new data source is created as a draft.
      trackRagStatusChange(
        "data_source",
        saved.id,
        status ?? TransitionStatus.draft,
        TransitionStatus.pending_review,
      );
      await queryClient.invalidateQueries({ queryKey: ["studio", "rag"] });
      returnToListing(data, saved.id);
    },
    [
      findIncompleteStep,
      persistDataSource,
      queryClient,
      returnToListing,
      setStepErrors,
      status,
      transitionDataSource,
    ],
  );

  const steps = useMemo<readonly WorkflowStepDefinition<WizardData>[]>(
    () => [
      {
        id: "define",
        label: t.steps.defineData(),
        description: t.steps.defineDataDescription(),
        render: (context: WorkflowStepContext<WizardData>) => (
          <StepDefineData
            context={context}
            errors={fieldErrors.define ?? {}}
            onClearError={(field) => clearFieldError("define", field)}
          />
        ),
        validate: ({ data }) =>
          validateStep(
            "define",
            validateDefineStep(data, {
              nameRequired: t.define.nameRequired(),
            }),
          ),
      },
      {
        id: "source",
        label: t.steps.sourceSystem(),
        description: t.steps.sourceSystemDescription(),
        render: (context: WorkflowStepContext<WizardData>) => (
          <StepSourceSystem
            context={context}
            errors={fieldErrors.source ?? {}}
            onClearError={(field) => clearFieldError("source", field)}
            sourceTypes={sourceTypes}
            sourceTypesPending={connectorsQuery.isPending}
            onSchemaChange={setConnectorSchema}
          />
        ),
        validate: ({ data }) =>
          validateStep("source", {
            ...validateSourceSystemStep(data, sourceTypes, {
              sourceTypeRequired: t.source.typeRequired(),
              connectorUnavailable: t.source.connectorUnavailable(),
            }),
            ...validateConfigureDataAccessStep(
              data,
              sourceTypes,
              connectorSchema?.sourceType === data.sourceType
                ? connectorSchema.schema
                : undefined,
            ),
          }),
      },
      {
        id: "configure",
        label: t.steps.configureDataAccess(),
        description: t.steps.configureDataAccessDescription(),
        render: (context: WorkflowStepContext<WizardData>) => (
          <StepConfigureDataAccess
            context={context}
            errors={fieldErrors.configure ?? {}}
            onClearError={(field) => clearFieldError("configure", field)}
          />
        ),
        validate: ({ data }) =>
          validateStep(
            "configure",
            validateClassificationStep(data, {
              classificationRequired: t.classification.required(),
            }),
          ),
      },
      {
        id: "ownership",
        label: t.steps.dataOwnership(),
        description: t.steps.dataOwnershipDescription(),
        render: (context: WorkflowStepContext<WizardData>) => (
          <StepDataOwnership
            context={context}
            errors={fieldErrors.ownership ?? {}}
          />
        ),
        validate: ({ data }) =>
          validateStep(
            "ownership",
            validateOwnershipStep(data, {
              ownersRequired: t.ownership.required(),
            }),
          ),
      },
      {
        id: "review",
        label: t.steps.review(),
        render: (context: WorkflowStepContext<WizardData>) => (
          <StepReview
            context={context}
            sourceTypes={sourceTypes}
          />
        ),
      },
    ],
    [
      clearFieldError,
      fieldErrors,
      sourceTypes,
      connectorsQuery.isPending,
      connectorSchema,
      validateStep,
    ],
  );

  if (isLoading) {
    return (
      <WorkflowStepperSkeleton
        backLink={header.backLink}
        label={t.loading.profile()}
      />
    );
  }

  if (mode === "add" && !user?.email) {
    return <Paragraph>{t.errors.profileLoad()}</Paragraph>;
  }

  const statusCallout = isRejected ? (
    <Callout
      severity="error"
      title={t.rejectedBanner.title()}
    >
      <Paragraph>
        {t.rejectedBanner.reasonLabel()}:{" "}
        {rejectionReason || t.rejectedBanner.noReason()}
      </Paragraph>
      <Paragraph>{t.rejectedBanner.resubmitHint()}</Paragraph>
    </Callout>
  ) : locked ? (
    <Callout
      severity="warning"
      title={t.readOnlyBanner.title()}
    >
      <Paragraph>{t.readOnlyBanner.description()}</Paragraph>
    </Callout>
  ) : undefined;

  return (
    <Box>
      <WorkflowStepperTemplate
        activeStepId={undefined}
        finalStepAction={{
          isDisabled: locked,
          label: t.actions.saveDraft(),
          onClick: (data) => handleDraftSave(data),
        }}
        header={header}
        initialData={initialWizardData}
        labels={labels}
        mode={mode === "edit" ? "edit" : "create"}
        navigation={{ mode: mode === "edit" ? "any" : "completed" }}
        notice={statusCallout}
        showStepDescriptions={false}
        onComplete={handleSubmit}
        steps={steps}
      />
      {isDraftSavedToastVisible ? (
        <ToastStack>
          <Toast
            autoHideDuration={SUCCESS_TOAST_AUTO_DISMISS_MS}
            isVisible
            onHide={() => setIsDraftSavedToastVisible(false)}
            role="status"
            severity="success"
            text={t.toasts.draftSaved()}
          />
        </ToastStack>
      ) : null}
    </Box>
  );
}
