import { useCallback } from "react";
import { Box, Paragraph, Radio, RadioGroup } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { getClassificationOptions, getPiiPolicyOptions } from "../constants";
import type { WizardData } from "../types";
import type { DataSourceFieldErrors } from "../validation";
import { dataSourceEditorTranslations as t } from "../translations";
import { dataSourceStepStyles as styles } from "./data-source-steps.styles";

// Step 3 captures who can access the data and the PII policy. The labels follow
// the design; `value` is the backend enum that gets saved (see constants.ts).
export function StepConfigureDataAccess({
  context,
  errors,
  onClearError,
}: {
  context: WorkflowStepContext<WizardData>;
  errors: DataSourceFieldErrors;
  onClearError: (field: keyof DataSourceFieldErrors) => void;
}) {
  const { data, updateData } = context;

  const handleAccessChange = useCallback(
    (value: string) => {
      onClearError("classification");
      updateData({ classification: value });
    },
    [onClearError, updateData],
  );

  return (
    <Box sx={styles.stack}>
      <RadioGroup
        label={t.classification.label()}
        onChange={(event) => handleAccessChange(event.target.value)}
        value={data.classification}
      >
        {getClassificationOptions().map((option) => (
          <Radio
            key={option.value}
            hint={t.classification.optionDescription(option.value)}
            label={option.label}
            value={option.value}
          />
        ))}
      </RadioGroup>
      {errors.classification && <Paragraph>{errors.classification}</Paragraph>}

      <RadioGroup
        label={t.classification.piiLabel()}
        onChange={(event) => updateData({ piiPolicy: event.target.value })}
        value={data.piiPolicy}
      >
        {getPiiPolicyOptions().map((option) => (
          <Radio
            key={option.value}
            hint={t.classification.piiPolicyDescription(option.value)}
            label={option.label}
            value={option.value}
          />
        ))}
      </RadioGroup>
    </Box>
  );
}
