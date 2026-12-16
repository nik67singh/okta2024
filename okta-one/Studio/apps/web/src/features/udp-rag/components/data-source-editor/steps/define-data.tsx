import { useCallback, type ChangeEvent } from "react";
import { Box, TextField } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import type { WizardData } from "../types";
import type { DataSourceFieldErrors } from "../validation";
import { dataSourceEditorTranslations as t } from "../translations";
import { dataSourceStepStyles as styles } from "./data-source-steps.styles";

export function StepDefineData({
  context,
  errors,
  onClearError,
}: {
  context: WorkflowStepContext<WizardData>;
  errors: DataSourceFieldErrors;
  onClearError: (field: keyof DataSourceFieldErrors) => void;
}) {
  const handleNameChange = useCallback(
    (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      onClearError("name");
      // The source name input was removed, so sourceName must follow the name.
      // Otherwise an edit loads a stale sourceName and saves it instead of the rename.
      context.updateData({
        name: event.target.value,
        sourceName: event.target.value,
      });
    },
    [context, onClearError],
  );

  const handleDescriptionChange = useCallback(
    (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      context.updateData({ description: event.target.value });
    },
    [context],
  );

  return (
    <Box sx={styles.stack}>
      <TextField
        errorMessage={errors.name}
        isFullWidth
        label={t.define.nameLabel()}
        onChange={handleNameChange}
        placeholder={t.define.namePlaceholder()}
        value={context.data.name}
      />
      <TextField
        isFullWidth
        isMultiline
        isOptional
        label={t.define.descriptionLabel()}
        onChange={handleDescriptionChange}
        placeholder={t.define.descriptionPlaceholder()}
        value={context.data.description}
      />
    </Box>
  );
}
