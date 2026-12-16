import { useCallback, useMemo } from "react";
import { Box, Paragraph } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { DefineOwnershipStep } from "@/components/common/ownership/DefineOwnershipStep";
import {
  ownerFromEmail,
  toOwnershipPayload,
  type OwnershipUser,
} from "@/features/skills/components/ownership-section";
import type { WizardData } from "../types";
import type { DataSourceFieldErrors } from "../validation";
import { dataSourceEditorTranslations as t } from "../translations";
import { dataSourceStepStyles as styles } from "./data-source-steps.styles";

function ownersFromEmails(ownerEmails: string[]): OwnershipUser[] {
  return ownerEmails.map((email, index) =>
    ownerFromEmail(email, { isCreator: index === 0 }),
  );
}

// Define ownership is the shared step the agent flows use too. The data source
// supplies its own copy and maps its ownerEmails draft to owner objects.
export function StepDataOwnership({
  context,
  errors,
}: {
  context: WorkflowStepContext<WizardData>;
  errors: DataSourceFieldErrors;
}) {
  const { data, updateData } = context;
  const owners = useMemo(
    () => ownersFromEmails(data.ownerEmails),
    [data.ownerEmails],
  );

  const handleOwnersChange = useCallback(
    (nextOwners: OwnershipUser[]) =>
      updateData({ ownerEmails: toOwnershipPayload(nextOwners) }),
    [updateData],
  );

  return (
    <Box sx={styles.stack}>
      <DefineOwnershipStep
        copy={t.ownership}
        showHeader={false}
        onOwnersChange={handleOwnersChange}
        owners={owners}
      />
      {errors.ownerEmails && <Paragraph>{errors.ownerEmails}</Paragraph>}
    </Box>
  );
}
