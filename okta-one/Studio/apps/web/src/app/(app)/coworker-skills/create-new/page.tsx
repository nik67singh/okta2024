"use client";

import { Box } from "@okta/odyssey-react-mui";
import { PageErrorCallout } from "@/components/common/feedback";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import { CreateExpertAgentNew } from "@/features/skills/components/create-expert-agent-new";
import { createExpertAgentNewTranslations as t } from "@/features/skills/components/create-expert-agent-new/translations";
import { editExpertAgentStyles as styles } from "@/features/skills/components/edit-expert-agent-new/index.styles";
import { useCapabilityContext } from "@/providers/Capability";

export default function CreateCoworkerSkillPage() {
  const { canUsePolicy, isLoading: capabilityLoading } = useCapabilityContext();
  const canCreate = canUsePolicy("skill:create");

  if (capabilityLoading) {
    return (
      <Box
        data-testid="create-expert-agent-page-loading"
        sx={styles.pageFeedback}
      >
        <LoadingSpinner />
      </Box>
    );
  }

  if (!canCreate) {
    return (
      <PageErrorCallout
        testId="create-expert-agent-page-permission-error"
        text={t.errors.permissionText()}
        title={t.errors.permissionTitle()}
      />
    );
  }

  return <CreateExpertAgentNew />;
}
