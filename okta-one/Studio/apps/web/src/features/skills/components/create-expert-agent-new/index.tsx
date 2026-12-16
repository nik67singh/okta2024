"use client";

import { DismissibleCallout } from "@/components/common/feedback";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { GlobalStyles } from "@mui/material";
import { Spacing3 } from "@okta/odyssey-design-tokens";
import { Box, Button, Dialog, Link, Paragraph } from "@okta/odyssey-react-mui";
import {
  WorkflowStepperTemplate,
  workflowStepperTranslations,
  type WorkflowStepDefinition,
  type WorkflowStepperLabels,
} from "@/components/common/workflow-stepper";
import { apiClient } from "@/lib/apiClient";
import { getUnprefixedUnprocessableDetail } from "../unprocessable-detail";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import {
  AddExpertAgentProfileStep,
  ChooseDataCollectionsStep,
  ChooseMcpToolsStep,
  SetUtterancesStep,
} from "./steps";
import {
  CREATE_EXPERT_AGENT_QUERY_STALE_MS,
  MIN_EXPERT_AGENT_UTTERANCES,
} from "./constants";
import { createExpertAgentNewTranslations as t } from "./translations";
import type { ExpertAgentDraft, ProfileErrors, ProfileField } from "./types";
import type { GeneratedSkill } from "../../types";
import { toOwnershipPayload } from "../ownership-section";
import { DefineOwnershipStep } from "@/components/common/ownership/DefineOwnershipStep";
import { useAuthContext } from "@/providers/Auth";
import { getExpertAgentNameError } from "../expert-agent-name";

const GENERATED_SKILL_PREFILL_STORAGE_KEY = "oap:skill-prefill";

const emptyInitialData: ExpertAgentDraft = {
  categoryId: "",
  description: "",
  owners: [],
  selectedCollectionId: "",
  selectedToolIds: [],
  skillName: "",
  systemInstruction: "",
  utterances: [],
};

function getGeneratedSkillPrefill(): GeneratedSkill | null {
  if (typeof window === "undefined") return null;

  const stored = window.sessionStorage.getItem(
    GENERATED_SKILL_PREFILL_STORAGE_KEY,
  );
  if (!stored) return null;

  try {
    return JSON.parse(stored) as GeneratedSkill;
  } catch {
    window.sessionStorage.removeItem(GENERATED_SKILL_PREFILL_STORAGE_KEY);
    return null;
  }
}

function removeGeneratedSkillPrefill() {
  if (typeof window === "undefined") return;

  window.sessionStorage.removeItem(GENERATED_SKILL_PREFILL_STORAGE_KEY);
}

export function CreateExpertAgentNew() {
  const { user } = useAuthContext();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [profileErrors, setProfileErrors] = useState<ProfileErrors>({});
  const [completionOpen, setCompletionOpen] = useState(false);
  const [savedAgentName, setSavedAgentName] = useState("");
  const [savedAgentId, setSavedAgentId] = useState("");
  const [generatedSkillPrefill] = useState(getGeneratedSkillPrefill);
  const createSkillMutation = apiClient.skills.useCreate();
  const categoriesQuery = apiClient.skills.useListCategories({
    staleTime: CREATE_EXPERT_AGENT_QUERY_STALE_MS,
  });

  const initialData = useMemo<ExpertAgentDraft>(() => {
    if (!generatedSkillPrefill) return emptyInitialData;

    const categoryId =
      categoriesQuery.data?.find(
        (category) =>
          category.category_name.toLowerCase() ===
          generatedSkillPrefill.category_name.toLowerCase(),
      )?.category_id ?? "";

    return {
      ...emptyInitialData,
      categoryId,
      description: generatedSkillPrefill.skill_description,
      skillName: generatedSkillPrefill.skill_name,
      utterances: generatedSkillPrefill.sample_utterances ?? [],
    };
  }, [categoriesQuery.data, generatedSkillPrefill]);

  const isResolvingGeneratedSkillPrefill =
    Boolean(generatedSkillPrefill?.category_name) &&
    Boolean(categoriesQuery.isLoading);

  useEffect(() => {
    if (!generatedSkillPrefill || isResolvingGeneratedSkillPrefill) return;

    removeGeneratedSkillPrefill();
  }, [generatedSkillPrefill, isResolvingGeneratedSkillPrefill]);

  const clearProfileError = useCallback((field: ProfileField) => {
    setProfileErrors((errors) => ({ ...errors, [field]: undefined }));
  }, []);

  const closeCompletionDialog = useCallback(() => {
    setCompletionOpen(false);
  }, []);

  const navigateToCreatedAgentList = useCallback(() => {
    setCompletionOpen(false);
    const params = new URLSearchParams({
      "agent-name": savedAgentName,
      id: savedAgentId,
    });
    router.push(`/coworker-skills?${params.toString()}`);
  }, [router, savedAgentId, savedAgentName]);

  const navigateToCreatedAgentEdit = useCallback(() => {
    if (!savedAgentId) return;

    setCompletionOpen(false);
    window.location.assign(
      `/coworker-skills/${savedAgentId}/edit?step=set-utterances`,
    );
  }, [savedAgentId]);

  const handleComplete = useCallback(
    async (data: ExpertAgentDraft) => {
      setSavedAgentName(data.skillName);
      let createdSkill;
      try {
        createdSkill = await createSkillMutation.create({
          category_id: data.categoryId,
          skill_description: data.description,
          skill_name: data.skillName,
          system_prompt_content: data.systemInstruction || undefined,
          tool_ids: data.selectedToolIds,
          utterances: data.utterances,
          owners: toOwnershipPayload(data.owners),
          collection_id: data.selectedCollectionId || undefined,
        });
      } catch (error) {
        // Re-throw a cap 422 as its bare sentence, so the shared stepper shows
        // it without StudioApiError's "Studio API error 422: " prefix.
        const capDetail = getUnprefixedUnprocessableDetail(error);
        throw capDetail ? new Error(capDetail) : error;
      }
      setSavedAgentId(createdSkill.skill_id);
      await queryClient.invalidateQueries({
        queryKey: ["studio", "skills", "list"],
      });
      setCompletionOpen(true);
    },
    [createSkillMutation, queryClient],
  );

  const labels = useMemo<WorkflowStepperLabels>(
    () => ({
      complete: t.completion.save(),
      next: workflowStepperTranslations.actions.next(),
      previous: workflowStepperTranslations.actions.previous(),
      retry: workflowStepperTranslations.actions.retry(),
      stepErrorTitle: workflowStepperTranslations.errors.title(),
    }),
    [],
  );

  const navigation = useMemo(() => ({ mode: "completed" as const }), []);

  const header = useMemo(
    () => ({
      backLink: { href: "/coworker-skills", label: t.title.backLink() },
      description: t.title.description(),
      title: t.title.heading(),
    }),
    [],
  );

  const steps = useMemo<readonly WorkflowStepDefinition<ExpertAgentDraft>[]>(
    () => [
      {
        id: "profile",
        label: t.steps.profile(),
        render: (context) => (
          <AddExpertAgentProfileStep
            categories={categoriesQuery.data ?? []}
            context={context}
            errors={profileErrors}
            onClearError={clearProfileError}
          />
        ),
        validate: async ({ data }) => {
          const errors: ProfileErrors = {
            categoryId: data.categoryId ? undefined : t.validation.category(),
            description: data.description.trim()
              ? undefined
              : t.validation.description(),
            skillName: data.skillName.trim()
              ? undefined
              : t.validation.expertAgentName(),
            systemInstruction: data.systemInstruction.trim()
              ? undefined
              : t.validation.systemInstruction(),
          };
          if (!Object.values(errors).some(Boolean)) {
            errors.skillName = await getExpertAgentNameError(data.skillName);
          }
          setProfileErrors(errors);

          if (Object.values(errors).some(Boolean)) {
            throw new Error(t.validation.profile());
          }
        },
      },
      {
        id: "utterances",
        isNextDisabled: ({ data }) =>
          data.utterances.length < MIN_EXPERT_AGENT_UTTERANCES,
        actionTooltip: ({ data }) =>
          data.utterances.length < MIN_EXPERT_AGENT_UTTERANCES
            ? t.hints.minimumUtterances()
            : undefined,
        label: t.steps.utterances(),
        render: (context) => <SetUtterancesStep context={context} />,
        validate: ({ data }) => {
          if (data.utterances.length < MIN_EXPERT_AGENT_UTTERANCES) {
            throw new Error(t.validation.utterances());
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
            currentUserEmail={user?.email}
            onOwnersChange={(owners) => context.updateData({ owners })}
            owners={context.data.owners}
          />
        ),
        showContentHeader: false,
      },
    ],
    [categoriesQuery.data, clearProfileError, profileErrors],
  );

  if (isResolvingGeneratedSkillPrefill) {
    return <LoadingSpinner label={t.completion.saving()} />;
  }

  return (
    <Box
      aria-busy={createSkillMutation.isPending}
      sx={{ position: "relative" }}
    >
      {createSkillMutation.isPending ? (
        <Box
          aria-label={t.completion.saving()}
          data-testid="create-expert-agent-saving"
          role="status"
          sx={{
            alignItems: "center",
            backgroundColor: "rgba(255, 255, 255, 0.82)",
            display: "flex",
            inset: 0,
            justifyContent: "center",
            position: "fixed",
            zIndex: (theme) => theme.zIndex.modal + 1,
          }}
        >
          <LoadingSpinner label={t.completion.saving()} />
        </Box>
      ) : null}
      <WorkflowStepperTemplate
        header={header}
        initialData={initialData}
        labels={labels}
        mode="create"
        navigation={navigation}
        onComplete={handleComplete}
        showStepDescriptions={false}
        steps={steps}
      />
      <GlobalStyles
        styles={{
          "[data-se='create-expert-agent-completion-dialog'] .MuiDialogActions-root":
            {
              paddingBlockStart: Spacing3,
            },
          "[data-se='create-expert-agent-completion-dialog'] a": {
            display: "inline-block",
            marginBlockStart: Spacing3,
          },
        }}
      />
      <Dialog
        testId="create-expert-agent-completion-dialog"
        isOpen={completionOpen}
        onClose={closeCompletionDialog}
        primaryCallToActionComponent={
          <Button
            isDisabled={!savedAgentId}
            label={t.completion.continueToEdit()}
            onClick={navigateToCreatedAgentEdit}
            variant="primary"
          />
        }
        secondaryCallToActionComponent={
          <Button
            label={t.completion.doItLater()}
            onClick={navigateToCreatedAgentList}
            variant="secondary"
          />
        }
        title={t.completion.title()}
        variant="default"
      >
        <DismissibleCallout
          role="status"
          severity="info"
          title={t.completion.nextStepsTitle()}
        >
          <Paragraph>{t.completion.nextStepsDescription()}</Paragraph>
          {savedAgentId ? (
            <Link
              href={`/coworker-skills/${savedAgentId}/edit?step=set-utterances`}
            >
              {t.completion.runUtteranceCollision()}
            </Link>
          ) : null}
        </DismissibleCallout>
      </Dialog>
    </Box>
  );
}
