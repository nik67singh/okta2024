import { Box, Callout, Paragraph, Subordinate } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { getClassificationOptions } from "../constants";
import type { SourceTypeOption, WizardData } from "../types";
import { dataSourceEditorTranslations as t } from "../translations";
import { reviewStyles as styles } from "./review.styles";

type ReviewRow = [label: string, value: string];

// One summary block: a title, then label/value rows with the label on the left.
// Blocks are separated by a divider, matching the Review and create frame. Empty
// values render as an em dash, as in the design.
function ReviewSection({ title, rows }: { title: string; rows: ReviewRow[] }) {
  return (
    <Box sx={styles.reviewSection}>
      <Paragraph>{title}</Paragraph>
      <Box sx={styles.reviewGrid}>
        {rows.map(([label, value]) => (
          <Box
            key={label}
            sx={styles.reviewRow}
          >
            <Subordinate>{label}</Subordinate>
            <Paragraph>{value || t.review.empty()}</Paragraph>
          </Box>
        ))}
      </Box>
    </Box>
  );
}

export function StepReview({
  context,
  sourceTypes,
}: {
  context: WorkflowStepContext<WizardData>;
  sourceTypes: SourceTypeOption[];
}) {
  const { data } = context;
  const selectedSource = sourceTypes.find((s) => s.value === data.sourceType);
  const classificationLabel = getClassificationOptions().find(
    (option) => option.value === data.classification,
  )?.label;

  const configRows: ReviewRow[] = (selectedSource?.fields ?? []).map(
    (field) => {
      const value = data.sourceConfig[field.key];
      if (!value) return [field.label, ""];
      return [field.label, String(value)];
    },
  );

  return (
    <Box sx={styles.reviewRoot}>
      <ReviewSection
        rows={[
          [t.review.name(), data.name],
          [t.review.description(), data.description],
        ]}
        title={t.review.dataDefinition()}
      />

      <ReviewSection
        rows={[
          [t.review.sourceType(), selectedSource?.label ?? ""],
          [t.review.datasourceType(), data.dbDataSourceType],
          ...configRows,
          [t.review.sourceName(), data.sourceName || data.name],
          [t.review.exclusionFilters(), data.exclusionFilters.join(", ")],
          [t.review.customTags(), data.customTags.join(", ")],
        ]}
        title={t.review.sourceSystem()}
      />

      <ReviewSection
        rows={[
          [
            t.review.classification(),
            classificationLabel ?? data.classification,
          ],
        ]}
        title={t.review.classificationGovernance()}
      />

      <ReviewSection
        rows={[[t.review.owners(), data.ownerEmails.join(", ")]]}
        title={t.review.ownership()}
      />

      <Callout
        severity="info"
        title={t.review.nextStepsTitle()}
      >
        <Paragraph>{t.review.nextSteps.intro()}</Paragraph>
        <ul>
          {t.review.nextSteps.items.map((getMessage, index) => (
            <li key={index}>{getMessage()}</li>
          ))}
        </ul>
      </Callout>
    </Box>
  );
}
