"use client";

import { useParams } from "next/navigation";
import { Box, Callout } from "@okta/odyssey-react-mui";
import { PageErrorCallout } from "@/components/common/feedback";
import { Toaster } from "@/components/ui/sonner";
import { WorkflowStepperSkeleton } from "@/components/common/workflow-stepper";
import { createExpertAgentNewTranslations } from "@/features/skills/components/create-expert-agent-new/translations";
import { EditExpertAgentNew } from "@/features/skills/components/edit-expert-agent-new";
import { editExpertAgentNewTranslations as t } from "@/features/skills/components/edit-expert-agent-new/translations";
import { apiClient, StudioApiError } from "@/lib/apiClient";
import { canEditSkillByScope } from "@/lib/capabilities";
import {
  isDeactivatedSkill,
  isSkillStatusEditable,
} from "@/types/studio-status";
import { editExpertAgentStyles as styles } from "@/features/skills/components/edit-expert-agent-new/index.styles";
import { useCapabilityContext } from "@/providers/Capability";

export default function EditCoworkerSkillPage() {
  const { skill_id } = useParams<{ skill_id: string }>();
  const { access, isLoading: capabilityLoading } = useCapabilityContext();
  const {
    data: skill,
    isPending: loading,
    error,
  } = apiClient.skills.useGet({ skillId: skill_id });
  const errorText =
    error instanceof StudioApiError && error.status === 404
      ? t.errors.notFound()
      : t.errors.load();

  const canEdit = skill != null && canEditSkillByScope(access, skill);
  const isDeactivated = skill != null && isDeactivatedSkill(skill);
  const isEditableStatus = skill != null && isSkillStatusEditable(skill.status);

  return (
    <>
      <Toaster />
      {loading || capabilityLoading ? (
        <WorkflowStepperSkeleton
          label={t.loading.expertAgent()}
          backLink={{
            href: "/coworker-skills",
            label: createExpertAgentNewTranslations.title.backLink(),
          }}
        />
      ) : null}

      {error ? (
        <PageErrorCallout
          testId="edit-expert-agent-page-error"
          text={errorText}
          title={t.errors.loadTitle()}
        />
      ) : null}

      {skill &&
      !error &&
      !loading &&
      !capabilityLoading &&
      canEdit &&
      isEditableStatus ? (
        <EditExpertAgentNew
          key={skill.skill_id}
          skill={skill}
        />
      ) : null}

      {skill &&
      !error &&
      !loading &&
      !capabilityLoading &&
      canEdit &&
      !isEditableStatus ? (
        <Box
          data-testid="edit-expert-agent-page-status-error"
          sx={styles.pageFeedback}
        >
          <Callout
            role="alert"
            severity={isDeactivated ? "info" : "error"}
            text={
              isDeactivated ? t.errors.deactivatedText() : t.errors.statusText()
            }
            title={
              isDeactivated
                ? t.errors.deactivatedTitle()
                : t.errors.statusTitle()
            }
          />
        </Box>
      ) : null}

      {skill && !error && !loading && !capabilityLoading && !canEdit ? (
        <PageErrorCallout
          testId="edit-expert-agent-page-permission-error"
          text={t.errors.permissionText()}
          title={t.errors.permissionTitle()}
        />
      ) : null}
    </>
  );
}
