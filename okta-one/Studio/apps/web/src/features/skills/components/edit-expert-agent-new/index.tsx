"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent,
} from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Modal, Portal } from "@mui/material";
import {
  Box,
  Button,
  Dialog,
  Link,
  Paragraph,
  Toast,
} from "@okta/odyssey-react-mui";
import { translate } from "@/locales/translator";
import type { SkillStatus } from "@/types/studio-status";
import {
  DismissibleCallout,
  SUCCESS_TOAST_AUTO_DISMISS_MS,
} from "@/components/common/feedback";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import {
  WorkflowStepperTemplate,
  WorkflowStepperSkeleton,
  workflowStepperTranslations,
  type WorkflowStepDefinition,
  type WorkflowStepContext,
  type WorkflowStepperLabels,
} from "@/components/common/workflow-stepper";
import {
  apiClient,
  type SkillResponse,
  type UtteranceResponse,
} from "@/lib/apiClient";
import { getUnprefixedUnprocessableDetail } from "../unprocessable-detail";
import { useAllCollections } from "@/features/collections/useAllCollections";
import { parseCollectionSource } from "@/features/collections/unified-collection";
import { toOwnershipPayload } from "../ownership-section";
import { DefineOwnershipStep } from "@/components/common/ownership/DefineOwnershipStep";
import { getExpertAgentNameError } from "../expert-agent-name";
import { useUdpToolGate } from "../skill-form/udp-tool-gate";
import {
  AddExpertAgentProfileStep,
  ChooseDataCollectionsStep,
  ChooseMcpToolsStep,
} from "../create-expert-agent-new/steps";
import { createExpertAgentNewTranslations as t } from "../create-expert-agent-new/translations";
import type {
  ExpertAgentDraft,
  ProfileErrors,
} from "../create-expert-agent-new/types";
import { severityForSimilarity } from "./collision-matches";
import { draftFromSkill } from "./draft-adapter";
import { CloneOrigin } from "../CloneOrigin";
import { EditUtterancesStep } from "./EditUtterancesStep";
import { ReviewAndSubmitStep } from "./ReviewAndSubmitStep";
import { getEditStepId, getEditStepUrl } from "./step-routing";
import { editExpertAgentNewTranslations as editT } from "./translations";
import { useCollisionCheck } from "./use-collision-check";
import { editExpertAgentStyles as styles } from "./index.styles";
import {
  canSaveEditDraft,
  getEditProfileErrors,
  hasRequiredUtterances,
} from "./validation";

const STAGING_COLLISION_STATUSES: SkillStatus[] = [
  "active",
  "pending",
  "staging",
];

type EditExpertAgentNewProps = {
  skill: SkillResponse;
};

export function EditExpertAgentNew({ skill }: EditExpertAgentNewProps) {
  const [cloneSaved, setCloneSaved] = useState(false);
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeStepId = getEditStepId(searchParams.get("step"));
  const [hasVisitedReview, setHasVisitedReview] = useState(false);
  const showRequiredErrors = hasVisitedReview || activeStepId === "review";
  useEffect(() => {
    if (activeStepId === "review") setHasVisitedReview(true);
  }, [activeStepId]);
  const handleStepChange = useCallback((stepId: string) => {
    window.history.pushState(
      null,
      "",
      getEditStepUrl(window.location.href, stepId),
    );
  }, []);
  const queryClient = useQueryClient();
  const {
    isChecking,
    error: collisionError,
    notification,
    dismissNotification,
    matches: collisionMatches,
    setMatches: setCollisionMatches,
    hasChecked: hasCheckedCollisions,
    setHasChecked: setHasCheckedCollisions,
    check: checkCollisions,
    guard,
    leave,
  } = useCollisionCheck(skill.skill_id);
  // Set by "View details" so the utterances step reveals the top collision even
  // when it is already the active step; the step clears it once handled.
  const [isCollisionRevealRequested, setIsCollisionRevealRequested] =
    useState(false);
  const handleCollisionRevealHandled = useCallback(
    () => setIsCollisionRevealRequested(false),
    [],
  );
  const handleToastNavigation = useCallback(
    (event: MouseEvent<HTMLDivElement>) => {
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey ||
        !(event.target instanceof Element) ||
        !event.target.closest("a")
      )
        return;
      event.preventDefault();
      handleStepChange("utterances");
      setIsCollisionRevealRequested(true);
      dismissNotification();
    },
    [dismissNotification, handleStepChange],
  );
  const [persistedUtterances, setPersistedUtterances] = useState<
    UtteranceResponse[]
  >(() => skill.utterances ?? []);
  const handleUtteranceSaved = useCallback(
    (saved: UtteranceResponse) => {
      setPersistedUtterances((current) =>
        current.some(
          (utterance) => utterance.utterance_id === saved.utterance_id,
        )
          ? current.map((utterance) =>
              utterance.utterance_id === saved.utterance_id ? saved : utterance,
            )
          : [...current, saved],
      );
      void queryClient.invalidateQueries({ queryKey: ["studio", "skills"] });
    },
    [queryClient],
  );
  const [initialData, setInitialData] = useState<ExpertAgentDraft | null>(null);
  const handleUtterancesDeleted = useCallback(
    (deleted: readonly UtteranceResponse[]) => {
      const deletedIds = new Set(
        deleted.map((utterance) => utterance.utterance_id),
      );
      setPersistedUtterances((current) =>
        current.filter((utterance) => !deletedIds.has(utterance.utterance_id)),
      );
      void queryClient.invalidateQueries({ queryKey: ["studio", "skills"] });
    },
    [queryClient],
  );
  const [profileErrors, setProfileErrors] = useState<ProfileErrors>({});
  const [isSaving, setIsSaving] = useState(false);
  const [isDraftSaveBlocked, setIsDraftSaveBlocked] = useState(false);
  const [saveNotification, setSaveNotification] = useState<{
    id: number;
    severity: "success" | "error";
    text: string;
  } | null>(null);
  const saveNotificationSequence = useRef(0);
  const dismissSaveNotification = useCallback(
    () => setSaveNotification(null),
    [],
  );
  const [saveError, setSaveError] = useState<string | null>(null);
  const saveErrorRef = useRef<HTMLDivElement>(null);
  const savingRef = useRef(false);
  const completeContextRef =
    useRef<WorkflowStepContext<ExpertAgentDraft>>(null);
  const persistedToolIdsRef = useRef(
    new Set((skill.tools ?? []).map((tool) => tool.tool_id)),
  );
  const originalPromptRef = useRef("");
  useEffect(() => {
    if (saveError && !isSaving) saveErrorRef.current?.focus();
  }, [saveError, isSaving]);
  const dismissSaveError = useCallback(() => setSaveError(null), []);
  const categoriesQuery = apiClient.skills.useListCategories({
    staleTime: 5 * 60 * 1000,
  });
  const toolsQuery = apiClient.tools.useList();
  const { collections } = useAllCollections();
  const availableTools = useMemo(
    () =>
      (toolsQuery.data ?? []).map((tool) => ({
        id: tool.id,
        mcpServerName: tool.mcpServerName ?? undefined,
        mcpUrl: tool.mcpUrl ?? undefined,
        name: tool.name,
        toolNames: tool.toolNames ?? undefined,
      })),
    [toolsQuery.data],
  );
  const { check: checkUdpToolGate, dialog: udpToolDialog } =
    useUdpToolGate(availableTools);

  useEffect(() => {
    let isCurrent = true;
    const loadPrompt = async () => {
      let prompt = "";
      if (skill.system_prompt_name) {
        try {
          const data = await apiClient.skills.getPrompt({
            skillId: skill.skill_id,
          });
          if (
            data &&
            typeof data === "object" &&
            "prompt" in data &&
            typeof data.prompt === "string"
          ) {
            prompt = data.prompt;
          }
        } catch {
          prompt = "";
        }
      }
      if (!isCurrent) return;
      originalPromptRef.current = prompt;
      setInitialData(draftFromSkill(skill, prompt));
    };
    void loadPrompt();
    return () => {
      isCurrent = false;
    };
  }, [skill]);

  const labels: WorkflowStepperLabels = {
    complete: editT.actions.submitForStaging(),
    next: workflowStepperTranslations.actions.next(),
    previous: workflowStepperTranslations.actions.previous(),
    retry: workflowStepperTranslations.actions.retry(),
    stepErrorTitle: workflowStepperTranslations.errors.title(),
  };

  const saveDraft = useCallback(
    async (
      data: ExpertAgentDraft,
      context: WorkflowStepContext<ExpertAgentDraft>,
      submitForStaging = false,
    ) => {
      if (
        savingRef.current ||
        isChecking ||
        isDraftSaveBlocked ||
        !canSaveEditDraft(data)
      )
        return;
      const shouldNavigate = activeStepId === "review" || submitForStaging;
      setSaveError(null);
      setSaveNotification(null);
      const selectedCollection = collections.find(
        (collection) => collection.id === data.selectedCollectionId,
      );
      const collectionSource = parseCollectionSource(
        selectedCollection?.source ?? skill.collection_source,
      );
      const promptChanged =
        data.systemInstruction.trim() !== originalPromptRef.current.trim();

      const proceedWithSave = async (nextData: ExpertAgentDraft) => {
        if (savingRef.current) return;
        savingRef.current = true;
        setIsSaving(true);
        let valuesSaved = false;
        try {
          // PUT is add-only: it inserts and embeds only utterances that aren't
          // already persisted, rather than deleting and re-embedding the whole
          // set on every save (see skills/routes.py update_skill). Edits and
          // deletes of EXISTING rows already go through their own PATCH/DELETE
          // calls above in EditUtterancesStep, so nextData.utterances at this
          // point is "persisted rows (unchanged) + newly typed/generated rows" —
          // send only the latter. Same case-insensitive/trim dedup rule as
          // _save_utterances so this never re-sends a row the server would skip
          // anyway, but also never sends nothing when the only change was a new
          // addition that happens to share casing with something already there.
          const persistedTexts = new Set(
            persistedUtterances.map((utterance) =>
              utterance.utterance_text.trim().toLowerCase(),
            ),
          );
          const newUtterances = nextData.utterances.filter(
            (utterance) => !persistedTexts.has(utterance.trim().toLowerCase()),
          );
          const saved = await apiClient.skills.update({
            skillId: skill.skill_id,
            body: {
              category_id: nextData.categoryId || null,
              collection_id: nextData.selectedCollectionId || null,
              collection_source: collectionSource || null,
              // guardrail_config is deliberately absent, not empty. The server only
              // writes the column when the key is present in the request body
              // (`"guardrail_config" in request.model_fields_set`), so omitting it
              // leaves the stored JSONB — blocked_topics, requires_hitl, and the
              // pii_policy this flow no longer edits — byte-identical. Sending
              // `{}` or a spread of the response would overwrite it instead.
              owners: toOwnershipPayload(nextData.owners),
              skill_description: nextData.description,
              skill_name: nextData.skillName,
              system_prompt_content:
                nextData.systemInstruction && promptChanged
                  ? nextData.systemInstruction
                  : undefined,
              utterances: newUtterances,
            },
          });
          valuesSaved = true;
          originalPromptRef.current = nextData.systemInstruction;
          if (saved.utterances) {
            setPersistedUtterances(saved.utterances);
            context.updateData({ localUtteranceMetadata: {} });
          }

          const nextToolIds = new Set(nextData.selectedToolIds);
          for (const toolId of nextToolIds) {
            if (persistedToolIdsRef.current.has(toolId)) continue;
            await apiClient.skills.addTool({
              skillId: saved.skill_id,
              body: { tool_id: toolId },
            });
            persistedToolIdsRef.current.add(toolId);
          }
          for (const toolId of persistedToolIdsRef.current) {
            if (nextToolIds.has(toolId)) continue;
            await apiClient.skills.removeTool({
              skillId: saved.skill_id,
              toolId,
            });
            persistedToolIdsRef.current.delete(toolId);
          }
          context.updateData({ selectedToolIds: nextData.selectedToolIds });

          if (submitForStaging) {
            // The draft is saved; failures below are about staging, not tools.
            valuesSaved = false;
            const collisionResult = await apiClient.skills.checkCollisions({
              skill_id: saved.skill_id,
              statuses: STAGING_COLLISION_STATUSES,
              utterances: (saved.utterances ?? []).map(
                (utterance) => utterance.utterance_text,
              ),
            });
            if (
              collisionResult.utterance_collisions.some(
                (match) => severityForSimilarity(match.similarity) === "high",
              )
            ) {
              throw new Error(editT.submitForStaging.collision());
            }
            await apiClient.skills.update({
              skillId: saved.skill_id,
              body: { status: "staging" },
            });
          }

          await queryClient.invalidateQueries({
            queryKey: ["studio", "skills"],
          });
          if (shouldNavigate && skill.source_skill_id) {
            setCloneSaved(true);
            savingRef.current = false;
            setIsSaving(false);
          } else if (shouldNavigate) {
            const params = new URLSearchParams({
              "agent-name": saved.skill_name,
              id: saved.skill_id,
            });
            router.push(`/coworker-skills?${params.toString()}`);
          } else {
            setSaveNotification({
              id: ++saveNotificationSequence.current,
              severity: "success",
              text: editT.saveDraft.success(saved.skill_name),
            });
            savingRef.current = false;
            setIsSaving(false);
          }
        } catch (error) {
          const capDetail = getUnprefixedUnprocessableDetail(error);
          const message = valuesSaved
            ? editT.errors.toolChangesFailed()
            : (capDetail ??
              (error instanceof Error ? error.message : editT.errors.save()));
          if (shouldNavigate) setSaveError(message);
          else
            setSaveNotification({
              id: ++saveNotificationSequence.current,
              severity: "error",
              text: editT.saveDraft.error(message),
            });
          savingRef.current = false;
          setIsSaving(false);
        }
      };

      const proceed = async (extraToolId?: string) => {
        const nextToolIds = extraToolId
          ? Array.from(new Set([...data.selectedToolIds, extraToolId]))
          : data.selectedToolIds;
        await proceedWithSave({ ...data, selectedToolIds: nextToolIds });
      };

      if (!checkUdpToolGate(collectionSource, data.selectedToolIds, proceed))
        return;
      await proceed();
    },
    [
      activeStepId,
      checkUdpToolGate,
      collections,
      isChecking,
      isDraftSaveBlocked,
      persistedUtterances,
      queryClient,
      router,
      skill,
    ],
  );

  const steps: readonly WorkflowStepDefinition<ExpertAgentDraft>[] = useMemo(
    () => [
      {
        id: "profile",
        label: t.steps.profile(),
        navigationStatus: (data) =>
          showRequiredErrors && Object.keys(getEditProfileErrors(data)).length
            ? "danger"
            : "neutral",
        render: (context) => (
          <AddExpertAgentProfileStep
            isNameAndDescriptionReadOnly={isChecking}
            skillId={skill.skill_id}
            categories={categoriesQuery.data ?? []}
            context={context}
            errors={
              showRequiredErrors
                ? { ...profileErrors, ...getEditProfileErrors(context.data) }
                : profileErrors
            }
            onClearError={(field) => {
              context.clearStepError();
              setProfileErrors((errors) => ({ ...errors, [field]: undefined }));
            }}
          />
        ),
        validate: async ({ data }) => {
          const errors = getEditProfileErrors(data);
          if (!Object.values(errors).some(Boolean)) {
            errors.skillName = await getExpertAgentNameError(
              data.skillName,
              skill.skill_id,
            );
          }
          setProfileErrors(errors);
          if (Object.values(errors).some(Boolean)) {
            throw new Error(t.validation.profile());
          }
        },
      },
      {
        id: "utterances",
        isNextDisabled: ({ data }) => !hasRequiredUtterances(data),
        label: t.steps.utterances(),
        actionTooltip: ({ data }) =>
          hasRequiredUtterances(data) ? undefined : t.hints.minimumUtterances(),
        navigationStatus: (data) =>
          showRequiredErrors && !hasRequiredUtterances(data)
            ? "danger"
            : "neutral",
        render: (context) => (
          <>
            {showRequiredErrors && !hasRequiredUtterances(context.data) ? (
              <Box sx={styles.saveError}>
                <DismissibleCallout
                  role="alert"
                  severity="error"
                  text={editT.errors.utterancesRequired()}
                />
              </Box>
            ) : null}
            <EditUtterancesStep
              isChecking={isChecking}
              collisionError={collisionError}
              onCheckCollisions={checkCollisions}
              collisionMatches={collisionMatches}
              isCollisionRevealRequested={isCollisionRevealRequested}
              onCollisionRevealHandled={handleCollisionRevealHandled}
              context={context}
              onCollisionMatchesChange={setCollisionMatches}
              onCollisionCheckChange={setHasCheckedCollisions}
              onUtteranceSaved={handleUtteranceSaved}
              onUtterancesDeleted={handleUtterancesDeleted}
              onSaveBlockedChange={setIsDraftSaveBlocked}
              persistedUtterances={persistedUtterances}
              skillId={skill.skill_id}
            />
          </>
        ),
        validate: ({ data }) => {
          if (data.utterances.length === 0) {
            throw new Error(editT.errors.utterancesRequired());
          }
        },
      },
      {
        description: t.steps.mcpToolsDescription(),
        id: "mcp-tools",
        isOptional: true,
        label: t.steps.mcpTools(),
        render: (context) => <ChooseMcpToolsStep context={context} />,
        showContentHeader: false,
      },
      {
        description: t.steps.dataCollectionsDescription(),
        id: "data-collections",
        isOptional: true,
        label: t.steps.dataCollections(),
        render: (context) => <ChooseDataCollectionsStep context={context} />,
        showContentHeader: false,
      },
      {
        description: t.steps.ownershipDescription(),
        id: "ownership",
        label: t.steps.ownership(),
        render: (context) => (
          <DefineOwnershipStep
            copy={t.ownership}
            onOwnersChange={(owners) => context.updateData({ owners })}
            owners={context.data.owners}
          />
        ),
        showContentHeader: false,
      },
      {
        id: "review",
        isNextDisabled: ({ data }) =>
          isChecking || isDraftSaveBlocked || !canSaveEditDraft(data),
        label: editT.review.title(),
        validate: (context) => {
          completeContextRef.current = context;
        },
        render: (context) => (
          <>
            {!canSaveEditDraft(context.data) ? (
              <Box sx={styles.saveError}>
                <DismissibleCallout
                  role="alert"
                  severity="error"
                  text={editT.errors.incompleteDraft()}
                />
              </Box>
            ) : null}
            {isChecking || collisionError ? (
              <Box sx={styles.saveError}>
                <DismissibleCallout
                  role={isChecking ? "status" : "alert"}
                  severity={isChecking ? "info" : "error"}
                  text={
                    isChecking
                      ? editT.collision.checkingReview()
                      : collisionError
                  }
                />
              </Box>
            ) : null}
            {saveError ? (
              <div
                ref={saveErrorRef}
                tabIndex={-1}
              >
                <Box sx={styles.saveError}>
                  <DismissibleCallout
                    closeLabel={t.actions.dismissNotice()}
                    onClose={dismissSaveError}
                    role="alert"
                    severity="error"
                    title={editT.errors.saveToast()}
                    text={saveError}
                  />
                </Box>
              </div>
            ) : null}
            <ReviewAndSubmitStep
              collections={collections}
              collisionMatches={collisionMatches}
              hasCheckedCollisions={hasCheckedCollisions}
              persistedUtterances={persistedUtterances}
              isChecking={isChecking}
              context={context}
              skill={skill}
            />
          </>
        ),
      },
    ],
    [
      categoriesQuery.data,
      checkCollisions,
      collisionError,
      isChecking,
      isDraftSaveBlocked,
      setCollisionMatches,
      setHasCheckedCollisions,
      collisionMatches,
      handleCollisionRevealHandled,
      isCollisionRevealRequested,
      collections,
      hasCheckedCollisions,
      dismissSaveError,
      handleUtteranceSaved,
      handleUtterancesDeleted,
      persistedUtterances,
      profileErrors,
      saveError,
      showRequiredErrors,
      skill,
    ],
  );

  if (!initialData) {
    return (
      <WorkflowStepperSkeleton
        label={editT.loading.expertAgent()}
        backLink={{ href: "/coworker-skills", label: t.title.backLink() }}
      />
    );
  }

  return (
    <>
      <div
        aria-busy={isSaving}
        inert={isSaving}
      >
        <WorkflowStepperTemplate
          activeStepId={activeStepId}
          finalStepAction={{
            tooltip: (data) =>
              hasRequiredUtterances(data)
                ? undefined
                : t.hints.minimumUtterances(),
            isDisabled: (data) =>
              isChecking || isDraftSaveBlocked || !canSaveEditDraft(data),
            label:
              skill.source_skill_id && activeStepId === "review"
                ? translate("studio.expertAgents.clone.saveAction")
                : editT.actions.saveAsDraft(),
            onClick: saveDraft,
            showOnAllSteps: true,
          }}
          header={{
            backLink: {
              href: "/coworker-skills",
              label: t.title.backLink(),
              onClick: (event) => {
                if (
                  event.button !== 0 ||
                  event.metaKey ||
                  event.ctrlKey ||
                  event.shiftKey ||
                  event.altKey
                )
                  return;
                event.preventDefault();
                router.push("/coworker-skills");
              },
            },
            subtitle:
              skill.source_skill_id && skill.source_skill_name ? (
                <CloneOrigin skill={skill} />
              ) : null,
            description:
              skill.source_skill_id && skill.source_skill_name
                ? undefined
                : editT.title.description(),
            title: editT.title.heading(skill.skill_name),
          }}
          initialData={initialData}
          labels={labels}
          mode="edit"
          navigation={{ mode: "any" }}
          onComplete={(data) => {
            if (completeContextRef.current)
              return saveDraft(data, completeContextRef.current, true);
          }}
          onStepChange={handleStepChange}
          showStepDescriptions={false}
          steps={steps}
        />
      </div>
      {notification || saveNotification ? (
        <Portal>
          <Box sx={styles.notificationStack}>
            {saveNotification ? (
              <Toast
                autoHideDuration={
                  saveNotification.severity === "success"
                    ? SUCCESS_TOAST_AUTO_DISMISS_MS
                    : 0
                }
                key={saveNotification.id}
                isDismissable={saveNotification.severity !== "success"}
                isVisible
                onHide={dismissSaveNotification}
                role={
                  saveNotification.severity === "error" ? "alert" : "status"
                }
                severity={saveNotification.severity}
                text={saveNotification.text}
              />
            ) : null}
            {notification ? (
              <Box sx={styles.collisionToast}>
                <div onClickCapture={handleToastNavigation}>
                  <Toast
                    autoHideDuration={0}
                    isDismissable
                    isVisible
                    linkText={editT.collision.viewDetails()}
                    linkUrl={notification.detailsUrl}
                    onHide={dismissNotification}
                    role="status"
                    severity="info"
                    text={editT.collision.ready(notification.agentName)}
                  />
                </div>
              </Box>
            ) : null}
          </Box>
        </Portal>
      ) : null}
      <Dialog
        isOpen={cloneSaved}
        onClose={() => router.push("/coworker-skills")}
        title={translate("studio.expertAgents.clone.savedTitle")}
        primaryCallToActionComponent={
          <Button
            label={t.completion.runUtteranceCollision()}
            variant="primary"
            onClick={() => {
              setCloneSaved(false);
              router.push(
                `/coworker-skills/${skill.skill_id}/edit?step=set-utterances`,
              );
            }}
          />
        }
        secondaryCallToActionComponent={
          <Button
            label={t.completion.doItLater()}
            variant="secondary"
            onClick={() => router.push("/coworker-skills")}
          />
        }
      >
        <DismissibleCallout
          severity="info"
          role="status"
          title={t.completion.nextStepsTitle()}
        >
          <Paragraph>{t.completion.nextStepsDescription()}</Paragraph>
          <Link href="/datasets">
            {translate("studio.expertAgents.actions.evalTesting")}
          </Link>
        </DismissibleCallout>
      </Dialog>
      <Dialog
        isOpen={guard.active}
        onClose={guard.reject}
        title={editT.collision.leaveTitle()}
        primaryCallToActionComponent={
          <Button
            label={editT.collision.stay()}
            onClick={guard.reject}
            variant="primary"
          />
        }
        secondaryCallToActionComponent={
          <Button
            label={editT.collision.leave()}
            onClick={leave}
            variant="secondary"
          />
        }
      >
        {editT.collision.leaveMessage()}
      </Dialog>
      <Modal
        disableEscapeKeyDown
        disableRestoreFocus
        hideBackdrop
        open={isSaving}
        sx={styles.pageLoader}
      >
        <div tabIndex={-1}>
          <LoadingSpinner label={editT.loading.saving()} />
        </div>
      </Modal>
      {udpToolDialog}
    </>
  );
}
